# Bouncer timing constraints. Replaces LibreLane's base.sdc, so everything it sets is repeated here.
# clk: the board clock. gsck: the SPI controller's clock at ui_in[4], unrelated to clk.
create_clock [get_ports clk] -name clk -period $::env(CLOCK_PERIOD)
set gsck_period 40.0
create_clock [get_ports {ui_in[4]}] -name gsck -period $gsck_period
set_clock_groups -asynchronous -group [get_clocks clk] -group [get_clocks gsck]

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

# The gate. The controller moves mosi (and cs_n) on the falling edge of sck, up to 6 ns late. The gate decides before the rising edge.
set_input_delay -add_delay -max 6.0 -clock [get_clocks gsck] -clock_fall [get_ports {ui_in[5] ui_in[3]}]
set_input_delay -add_delay -min 0.0 -clock [get_clocks gsck] -clock_fall [get_ports {ui_in[5] ui_in[3]}]

set_driving_cell -lib_cell [lindex [split $::env(SYNTH_DRIVING_CELL) "/"] 0] -pin [lindex [split $::env(SYNTH_DRIVING_CELL) "/"] 1] [all_inputs]
set_load [expr $::env(OUTPUT_CAP_LOAD) / 1000.0] [all_outputs]
set_clock_uncertainty $::env(CLOCK_UNCERTAINTY_CONSTRAINT) [all_clocks]
set_clock_transition $::env(CLOCK_TRANSITION_CONSTRAINT) [all_clocks]
set_timing_derate -early [expr 1-[expr $::env(TIME_DERATING_CONSTRAINT) / 100.0]]
set_timing_derate -late [expr 1+[expr $::env(TIME_DERATING_CONSTRAINT) / 100.0]]
if { [info exists ::env(OPENLANE_SDC_IDEAL_CLOCKS)] && $::env(OPENLANE_SDC_IDEAL_CLOCKS) } { unset_propagated_clock [all_clocks] } else { set_propagated_clock [all_clocks] }
