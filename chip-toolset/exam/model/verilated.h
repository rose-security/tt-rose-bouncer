// Stands in for Verilator when the exam runs on the examinee's model (exam.py FOLDER known --model).   SPDX-License-Identifier: Apache-2.0
#pragma once
#include <cstdint>
struct VerilatedContext { uint32_t seed = 1; void threads(int) {} void randReset(int) {} void randSeed(int s) { seed = uint32_t(s); } };
struct Verilated { static void threadContextp(VerilatedContext*) {} };
