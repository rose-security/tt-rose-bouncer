# make -C sim cosim    lockstep: RTL against the independent model
NC ?= 4
RTL = ../src/bn_cluster.v ../src/bn_core.v ../src/bn_fifo.v ../src/bn_mem.v
cosim: obj_cosim/cosim
obj_cosim/cosim: cosim.cpp ../model/model.hpp $(RTL)
	verilator --cc --exe --build -j 8 -O3 -Wno-fatal -Wno-lint --public-flat-rw -DBN_BEHAV_MEM -DBN_BEHAV_ICG -GN=$(NC) \
	  -CFLAGS "-std=c++17 -O2 -DNC=$(NC)" --Mdir obj_cosim --top-module bn_cluster $(RTL) cosim.cpp -o cosim > obj_cosim.log 2>&1 || (tail -30 obj_cosim.log; false)
clean:
	rm -rf obj_* *.log
.PHONY: clean cosim
# make -C sim board    shared library with the complete chip, for the protocol tests
ALL = ../src/project.v ../src/bn_cluster.v ../src/bn_core.v ../src/bn_fifo.v ../src/bn_mem.v ../src/bn_gate.v ../src/bn_host.v ../src/bn_eth.v
board: libbsim.dylib
libbsim.dylib: bsim.cpp $(ALL)
	verilator --cc --build -j 8 -O3 --x-initial unique --x-assign unique -Wno-fatal -Wno-lint -DBN_BEHAV_MEM -DBN_BEHAV_ICG -DBN_COV -CFLAGS "-fPIC -O2 -std=c++17" --Mdir obj_board \
	  --top-module tt_um_rose_security_bouncer $(ALL) > obj_board.log 2>&1 || (tail -30 obj_board.log; false)
	VR=$$(verilator --getenv VERILATOR_ROOT); c++ -std=c++17 -O2 -fPIC -shared -o $@.new bsim.cpp -Iobj_board -I$$VR/include -I$$VR/include/vltstd \
	  obj_board/libVtt_um_rose_security_bouncer.a obj_board/libverilated.a -lpthread && mv $@.new $@        # running tests keep the old file
.PHONY: board
# make -C sim eth      Ethernet, its firewall and the guard, on the complete chip
eth: obj_eth/eth
obj_eth/eth: eth.cpp $(ALL)
	verilator --cc --exe --build -j 8 -O3 --x-initial unique --x-assign unique -Wno-fatal -Wno-lint -DBN_BEHAV_MEM -DBN_BEHAV_ICG -CFLAGS "-O2 -std=c++17" --Mdir obj_eth \
	  --top-module tt_um_rose_security_bouncer $(ALL) eth.cpp -o eth > obj_eth.log 2>&1 || (grep -E "error|Error" obj_eth.log | head -20; false)
.PHONY: eth
