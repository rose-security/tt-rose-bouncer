# SPDX-License-Identifier: Apache-2.0
# How to measure the ways through latches. Example from a chip whose program memory was made of latches: each flip-flop mem.open[i] opens the 16 latches of a word for one clock.
# Change the names (top module, mem.open, 64) and run it inside the LibreLane container, once for each corner:
#   LIB = the .lib file of the corner, NL = final/nl/TOP.nl.v, SDC = final/sdc/TOP.sdc, SPEF = final/spef/nom/TOP.nom.spef, C = a name for the corner
#   docker run --rm -v $HOME/tt-build:$HOME/tt-build -e LIB=... -e NL=... -e SDC=... -e SPEF=... -e C=slow --entrypoint sta ghcr.io/librelane/librelane:3.1.0 -exit FOLDER/latch.tcl
# FOLDER has to be inside the mounted folder. Slack "MET" everywhere = good.
# Not measured by it: hold when a latch closes. It is safe only if the data stays the same for a clock after that.
read_liberty $::env(LIB)
read_verilog $::env(NL)
link_design tt_um_pinlet
source $::env(SDC)
read_spef $::env(SPEF)
set o {}
for {set i 0} {$i < 64} {incr i} {
  set p {}
  foreach x [get_pins -of_objects [get_nets "mem.open\\\[$i\\\]"]] { if {[get_property $x direction] == "output"} { set p $x } }
  if {$p == {} || ![string match "*/Q" [get_full_name $p]]} { puts "BAD: open $i is driven by '[expr {$p == {} ? {nothing} : [get_full_name $p]}]'"; exit 1 }
  create_generated_clock -name o$i -source [get_ports clk] -divide_by 2 $p
  lappend o o$i
}
set_propagated_clock [all_clocks]
puts "=== opening a word -> read -> next flip-flop, $::env(C)"
report_checks -path_delay max -from [get_clocks $o] -to [get_clocks clk] -format full_clock_expanded
puts "=== dd -> latch"
report_checks -path_delay max -to [get_clocks $o] -format end -group_count 3
exit
