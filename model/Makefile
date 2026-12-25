# make        build the shared library and the self-test
# make test   run the self-test
# make asan   run the self-test with address and undefined-behaviour sanitizers
CXX      ?= clang++
CXXFLAGS ?= -O2
FLAGS     = -std=c++17 -Wall -Wextra $(CXXFLAGS)
B         = build
LIB       = $(B)/libbouncer_model.$(if $(filter Darwin,$(shell uname)),dylib,so)

all: $(LIB) $(B)/selftest

$(LIB): capi.cpp model.hpp | $(B)
	$(CXX) $(FLAGS) -fPIC -fvisibility=hidden -shared -o $@ capi.cpp

$(B)/selftest: selftest.cpp model.hpp | $(B)
	$(CXX) $(FLAGS) -o $@ selftest.cpp

$(B)/selftest_asan: selftest.cpp model.hpp | $(B)
	$(CXX) $(FLAGS) -g -O1 -fsanitize=address,undefined -fno-sanitize-recover=all -o $@ selftest.cpp

$(B):
	mkdir -p $@

test: $(B)/selftest
	$<

asan: $(B)/selftest_asan
	$<

clean:
	rm -rf $(B)

.PHONY: all test asan clean
