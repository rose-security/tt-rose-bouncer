# Bouncer timing constraints. Replaces LibreLane's base.sdc, so everything it sets is repeated here.
# clk: the board clock. gsck: the SPI controller's clock at ui_in[4], unrelated to clk.
create_clock [get_ports clk] -name clk -period $::env(CLOCK_PERIOD)
# Not in the clock tree step: the tool would even out all delays of the gate with 250 buffers, but there every delay has a purpose. Its small clock tree is in src/bn_gate.v.
set gate_clock [expr { ![info exists ::env(STEP_ID)] || $::env(STEP_ID) ne "OpenROAD.CTS" }]
if { $gate_clock } {
    create_clock [get_ports {ui_in[4]}] -name gsck -period 20.0
    set_clock_groups -asynchronous -group [get_clocks clk] -group [get_clocks gsck]
}

set_max_fanout $::env(MAX_FANOUT_CONSTRAINT) [current_design]
if { [info exists ::env(MAX_TRANSITION_CONSTRAINT)] } { set_max_transition $::env(MAX_TRANSITION_CONSTRAINT) [current_design] }
if { [info exists ::env(MAX_CAPACITANCE_CONSTRAINT)] } { set_max_capacitance $::env(MAX_CAPACITANCE_CONSTRAINT) [current_design] }

set in_d  [expr $::env(CLOCK_PERIOD) * $::env(IO_DELAY_CONSTRAINT) / 100]
set out_d [expr $::env(CLOCK_PERIOD) * $::env(IO_DELAY_CONSTRAINT) / 100]
set clk_in {}
foreach p [all_inputs] {
    set n [get_property $p full_name]
    if { $n ne "clk" && $n ne "ui_in\[4\]" } { lappend clk_in $p }
}
set_input_delay $in_d -clock [get_clocks clk] $clk_in
set_output_delay $out_d -clock [get_clocks clk] [all_outputs]
# RMII inputs. ui_in[4] is a data pin here and the clock of the gate otherwise. The PHY may change its data 2 ns after the clock:
# hold is checked with a change after 0.5 ns, which leaves 1.5 ns for different delays of clock and data outside this block.
# RMII always runs at 50 MHz: its falling edge comes 10 ns after the rising one, not half a CLOCK_PERIOD. ui_in[4] is the slow pin (it passes the
# clock gate's buffers), so only this pin gets the difference back.
set_input_delay -max [expr $in_d - (10.0 - $::env(CLOCK_PERIOD) / 2)] -clock [get_clocks clk] [get_ports {ui_in[4]}]
set_input_delay -min 0.5 -clock [get_clocks clk] [get_ports {ui_in[3] ui_in[4] ui_in[5] ui_in[6] ui_in[7] uio_in[0]}]

# The gate, for a controller with a 50 MHz clock: mosi is steady 2 ns before the rising edge (what flash chips ask for), cs_n 6 ns before it.
if { $gate_clock } {
    set_input_delay -add_delay -max 8.0 -clock [get_clocks gsck] -clock_fall [get_ports {ui_in[5]}]
    set_input_delay -add_delay -max 4.0 -clock [get_clocks gsck] -clock_fall [get_ports {ui_in[3]}]
    set_input_delay -add_delay -min 0.0 -clock [get_clocks gsck] -clock_fall [get_ports {ui_in[5] ui_in[3]}]
    # The same pin carries Ethernet data of clk. The clock groups say that the two have nothing to do with each other, but the timing tool still lets the
    # data of clk pass through the latch at the last possible moment and then finds a path that is 0.8 ns too long.
    set m [get_pins -quiet u_gate.u_m.lat/D]
    if { [llength $m] > 0 } { set_false_path -from [get_clocks clk] -through $m }
    # Three places look at this clock as if it were data: is the pulse on the flash's wire, was the clock low, was it high long enough?
    # They compare the clock with itself some delay cells earlier, which no setup or hold check describes. tools/gate_sta.py checks them.
    foreach x {u_gate.u_kp.dly/A u_gate.u_nck.dly/A u_gate.u_dw.g?0?.dly/A} {
        set p [get_pins -quiet $x]
        if { [llength $p] > 0 } { set_false_path -through $p }
    }
}

# The proof of the gate (formal/) counts in delay cells: a bit is judged in 3 cells, new counters in 8. The clock leaves far more time than that, so the layout tool
# would put this logic far away with weak buffers. These limits (for the typical corner, where a cell takes 0.36 ns) make it hurry. Not for the final timing
# analysis, which looks at the other corners too: there tools/gate_sta.py checks the same promises with the delay cells of each corner.
if { $gate_clock && [info exists ::env(STEP_ID)] && $::env(STEP_ID) ne "OpenROAD.STAPostPNR" } {
    set sw [get_pins -quiet u_gate.u_icg.icg/GATE]
    set latch [get_pins -quiet u_gate.u_m.lat/GATE_N]
    set ckf {}
    foreach x [get_pins -quiet -of_objects [get_nets -quiet u_gate.ckf]] { if { [string match "*/CLK" [get_property $x full_name]] } { lappend ckf $x } }
    if { [llength $sw] > 0 && [llength $latch] > 0 && [llength $ckf] > 0 } {
        # Without the next line the tool adds the time that mosi may arrive after the latch has opened, and sees 8 ns that are not there.
        set_false_path -setup -through [get_pins u_gate.u_m.lat/D]
        set_max_delay 0.9 -ignore_clock_latency -from $latch -to $sw
        # 2.2 ns of this are the latch and the four delay cells, the rest is the decision
        set_max_delay 3.05 -ignore_clock_latency -from $latch -through [get_pins u_gate.u_dm.g*dly/X] -to $sw
        set_max_delay 2.5 -ignore_clock_latency -from $ckf -to $sw
        # The same check on its way into the counters. It has time until their clock, but the line above hides how late mosi may come, so the tool would put delays here.
        foreach x $ckf {
            set d [get_pins -quiet [string map {/CLK /D} [get_property $x full_name]]]
            if { [llength $d] > 0 } { set_max_delay 3.5 -ignore_clock_latency -from $latch -through [get_pins u_gate.u_dm.g*dly/X] -to $d }
        }
        set_max_delay 0.9 -ignore_clock_latency -from [get_pins u_gate.u_kp.ff/CLK] -to $sw
        foreach x [get_pins -quiet -of_objects [get_nets -quiet u_gate.kn]] {        ;# kn is a register of the falling edge, behind an inverter
            if { [string match "*/Q" [get_property $x full_name]] } { set_max_delay 0.9 -ignore_clock_latency -from [get_pins [string map {/Q /CLK} [get_property $x full_name]]] -to $sw }
        }
        # This register only listens to itself and to signals that stand still or have no timing: no margin for hold, or the tool puts a delay behind its output.
        set_clock_uncertainty -hold 0.02 [get_pins u_gate.u_kp.ff/CLK]
    }
}

# The layout tool repairs hold times before it knows the real wires, and only in the typical corner. The memories have their own long clock wires, and there the
# estimate was 0.1 ns too good: a finished layout was 0.04 ns short in the fast corner. So the tool has to leave 0.12 ns more there. Not in the final timing analysis.
if { [info exists ::env(STEP_ID)] && $::env(STEP_ID) ne "OpenROAD.STAPostPNR" } {
    set mem [get_pins -quiet *sram/A_CLK]
    if { [llength $mem] > 0 } { set_clock_uncertainty -hold [expr $::env(CLOCK_UNCERTAINTY_CONSTRAINT) + 0.12] $mem }
}

set_driving_cell -lib_cell [lindex [split $::env(SYNTH_DRIVING_CELL) "/"] 0] -pin [lindex [split $::env(SYNTH_DRIVING_CELL) "/"] 1] [all_inputs]
set_load [expr $::env(OUTPUT_CAP_LOAD) / 1000.0] [all_outputs]
set_clock_uncertainty $::env(CLOCK_UNCERTAINTY_CONSTRAINT) [all_clocks]
set_clock_transition $::env(CLOCK_TRANSITION_CONSTRAINT) [all_clocks]
set_timing_derate -early [expr 1-[expr $::env(TIME_DERATING_CONSTRAINT) / 100.0]]
set_timing_derate -late [expr 1+[expr $::env(TIME_DERATING_CONSTRAINT) / 100.0]]
if { [info exists ::env(OPENLANE_SDC_IDEAL_CLOCKS)] && $::env(OPENLANE_SDC_IDEAL_CLOCKS) } { unset_propagated_clock [all_clocks] } else { set_propagated_clock [all_clocks] }
