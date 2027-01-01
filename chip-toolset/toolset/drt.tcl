# Copyright 2026 LibreLane Contributors
#
# Adapted from OpenLane
#
# Copyright 2022-2023 Efabless Corporation
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# ---- changed by the chip toolset: our own list of rounds for the first drawing, not for the antenna repair. Everything else is LibreLane's file.
# One round: size offset tries drc-cost marker-cost fixed-cost decay ripup(0 = mistakes, 1 = all, 2 = near mistakes) follow-guides.
# The list is the router's own 65 rounds (OpenROAD, BSD-3-Clause) with two changes: fewer tries per wire in rounds 0 and 1,
# and when two rounds in a row bring nothing, straight on to the next strong round.
set chip_rounds {{7 0 1 8 0 8 0.95 1 1} {7 -2 2 8 8 8 0.95 1 1} {7 -5 3 8 8 8 0.95 1 1} {7 0 8 8 32 16 0.95 0 0} {7 -1 8 8 32 16 0.95 0 0} {7 -2 8 8 32 16 0.95 0 0} {7 -3 8 8 32 16 0.95 0 0} {7 -4 8 8 32 16 0.95 0 0} {7 -5 8 8 32 16 0.95 0 0} {7 -6 8 8 32 16 0.95 0 0} {7 0 8 16 32 24 0.95 0 0} {7 -1 8 16 32 24 0.95 0 0} {7 -2 8 16 32 24 0.95 0 0} {7 -3 8 16 32 24 0.95 0 0} {7 -4 8 16 32 24 0.95 0 0} {7 -5 8 16 32 32 0.95 0 0} {7 -6 8 16 32 32 0.95 0 0} {7 -3 8 8 32 32 0.95 1 0} {7 0 8 32 32 32 0.95 0 0} {7 -1 8 32 32 32 0.95 0 0} {7 -2 8 32 32 80 0.95 0 0} {7 -3 8 32 32 80 0.95 0 0} {7 -4 8 32 32 80 0.95 0 0} {7 -5 8 8 32 80 0.95 2 0} {7 -6 8 32 32 80 0.95 0 0} {5 -2 8 8 32 80 0.95 1 0} {7 0 8 64 64 80 0.95 0 0} {7 -1 8 64 64 80 0.95 0 0} {7 -2 8 64 64 80 0.95 0 0} {7 -3 8 64 64 80 0.95 0 0} {7 -4 8 8 32 400 0.95 2 0} {7 -5 8 64 64 400 0.95 0 0} {7 -6 8 64 64 400 0.95 0 0} {3 -1 8 8 32 400 0.95 1 0} {7 0 8 128 128 400 0.95 0 0} {7 -1 8 128 128 400 0.95 0 0} {7 -2 8 128 128 400 0.95 0 0} {7 -3 8 8 32 400 0.95 2 0} {7 -4 8 128 128 400 0.95 0 0} {7 -5 8 128 128 400 0.95 0 0} {7 -6 8 128 128 800 0.99 0 0} {3 -2 8 8 32 800 0.99 1 0} {7 0 16 128 128 800 0.99 0 0} {7 -1 16 128 128 800 0.99 0 0} {7 -2 16 8 32 800 0.99 2 0} {7 -3 16 128 128 800 0.99 0 0} {7 -4 16 128 128 800 0.99 0 0} {7 -5 16 128 128 800 0.99 0 0} {7 -6 16 128 128 800 0.99 0 0} {3 0 8 8 32 800 0.99 1 0} {7 0 32 256 256 800 0.999 0 0} {7 -1 32 8 32 800 0.999 2 0} {7 -2 32 256 256 800 0.999 0 0} {7 -3 32 256 256 800 0.999 0 0} {7 -4 32 256 256 800 0.999 0 0} {7 -5 32 256 256 800 0.999 0 0} {7 -6 32 256 256 800 0.999 0 0} {3 -1 8 8 32 800 0.999 1 0} {7 0 64 8 32 800 0.999 2 0} {7 -1 64 512 512 800 0.999 0 0} {7 -2 64 512 512 800 0.999 0 0} {7 -3 64 512 512 800 0.999 0 0} {7 -4 64 512 512 800 0.999 0 0} {7 -5 64 512 512 800 0.999 0 0} {7 -6 64 512 512 800 0.999 0 0}}
set chip_strong {23 30 43 51 58 61}
proc chip_draw {args} {
    global chip_rounds chip_strong
    set f [open $::env(STEP_DIR)/rounds.txt w]; set i 0; set last -1; set same 0
    detailed_route {*}$args -single_step_dr
    while {$i < 65} {
        set t [clock milliseconds]; drt::step_dr {*}[lindex $chip_rounds $i]; set n [detailed_route_num_drvs]
        puts "\[INFO\] round $i: $n mistakes left"; puts $f "$i [expr ([clock milliseconds]-$t)/1000.0] $n"; flush $f
        if {$n == 0} break
        if {$n == $last} {incr same} else {set same 0}
        set last $n; set j [expr $i+1]
        if {$i >= 3 && $same >= 1 && $n <= 64} { foreach s $chip_strong { if {$s > $i} {set j $s; break} }; set same 0 }
        set i $j
    }
    drt::step_end; close $f
}

proc drt_run {i args} {
    set directory "drt-run-${i}"
    file mkdir "$::env(STEP_DIR)/$directory"
    set output_drc "-output_drc $::env(STEP_DIR)/$directory/$::env(DESIGN_NAME).drc"
    if {[file tail [info script]] eq "drt.tcl"} { chip_draw {*}$args {*}$output_drc } else { log_cmd detailed_route {*}$args {*}$output_drc }
    if { $::env(DRT_SAVE_SNAPSHOTS) } {
        foreach snapshot [glob -nocomplain $::env(STEP_DIR)/drt_iter*.odb] {
            file rename -force $snapshot $::env(STEP_DIR)/$directory/[file tail $snapshot]
        }
    }
    foreach drc_file [glob -nocomplain $::env(STEP_DIR)/$directory/*.drc] {
        file copy -force $drc_file $::env(STEP_DIR)/[file tail $drc_file]
    }
    write_db $::env(STEP_DIR)/$directory/$::env(DESIGN_NAME).odb
}

proc drt_ndr {} {
    # Create NDRs
    if { [info exists ::env(NON_DEFAULT_RULES)] } {
        dict for {ndr_name values} $::env(NON_DEFAULT_RULES) {
            puts "Creating NDR for $ndr_name:"
            dict with values {
                puts "  width: $width"
                puts "  spacing: $spacing"
                puts "  via: $via"

                if {$via eq "None"} {
                    create_ndr -name $ndr_name \
                        -width $width \
                        -spacing $spacing
                } else {
                    create_ndr -name $ndr_name \
                        -width $width \
                        -spacing $spacing \
                        -via $via
                }
            }
        }
    }

    # Assign NDRs to nets
    if { [info exists ::env(DRT_ASSIGN_NDR)] } {
        dict for {net_regex ndr_name} $::env(DRT_ASSIGN_NDR) {
            puts "\[INFO\] Assigning NDR '$ndr_name' to nets matching '$net_regex'"
            if { $net_regex != {^$} } {
                set odb_nets [$::block getNets]
                foreach net $odb_nets {
                    set net_name [odb::dbNet_getName $net]
                    if { [regexp "$net_regex" $net_name full] } {
                        puts "\[INFO\] Net '$net_name' matched '$net_regex', assigning NDR '$ndr_name'…"
                        assign_ndr -ndr $ndr_name -net $net_name
                    }
                }
            }
        }
    }

    # Disable auto-taper on selected nets (keep full NDR width all the way to the pins)
    if { [info exists ::env(DRT_DISABLE_AUTO_TAPER)] } {
        foreach net_regex $::env(DRT_DISABLE_AUTO_TAPER) {
            puts "\[INFO\] Disabling detailed-routing auto-taper on nets matching '$net_regex'"
            if { $net_regex != {^$} } {
                set odb_nets [$::block getNets]
                foreach net $odb_nets {
                    set net_name [odb::dbNet_getName $net]
                    if { [regexp "$net_regex" $net_name full] } {
                        puts "\[INFO\] Net '$net_name' matched '$net_regex', disabling auto-taper…"
                        set_routing_auto_taper -net $net_name -disable
                    }
                }
            }
        }
    }
}
