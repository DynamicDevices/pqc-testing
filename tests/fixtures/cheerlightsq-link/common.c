/* SPDX-License-Identifier: MIT */
int platform_random(void);
int common_random(void) { return platform_random(); }
