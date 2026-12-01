# T099 pack_eval (host pve1-gpu, clone 53bc0b3c, 160 s)

## Hunks, slice `held_out`: n=13 tasks, 255 hunks (225 in non-test .py)

hunks in a seed file: 0.988; inside a symbol today's seed names: 0.588; seed.text max 1476 B; tasks changing an existing test file: 12, of which the changed test is in the seed's top 5: 11

| variant | budget B | mean bytes | hunks inside packed lines | any overlap | inside a named symbol | non-test .py hunks inside | tasks with >=1 | test file hit (tasks) | marginal cov per KB |
|---|---|---|---|---|---|---|---|---|---|
| bodies | 1500 | 1467 | 0.067 (task mean 0.072) | 0.067 | 0.067 | 0.071 | 7 | 0/12 | 0.046 |
| bodies | 3000 | 2959 | 0.133 (task mean 0.143) | 0.133 | 0.133 | 0.151 | 9 | 0/12 | 0.044 |
| bodies | 4500 | 4468 | 0.11 (task mean 0.149) | 0.11 | 0.11 | 0.124 | 8 | 0/12 | -0.015 |
| bodies | 6000 | 5972 | 0.239 (task mean 0.259) | 0.239 | 0.239 | 0.267 | 11 | 0/12 | 0.086 |
| bodies | 9000 | 8957 | 0.302 (task mean 0.32) | 0.302 | 0.302 | 0.338 | 11 | 0/12 | 0.021 |
| bodies | 12000 | 11957 | 0.29 (task mean 0.311) | 0.29 | 0.29 | 0.302 | 10 | 0/12 | -0.004 |
| bodies | 18000 | 17971 | 0.408 (task mean 0.426) | 0.408 | 0.408 | 0.404 | 11 | 0/12 | 0.020 |
| ladder | 1500 | 1475 | 0.024 (task mean 0.029) | 0.027 | 0.478 | 0.027 | 6 | 0/12 | 0.016 |
| ladder | 3000 | 2975 | 0.086 (task mean 0.112) | 0.09 | 0.573 | 0.098 | 9 | 0/12 | 0.041 |
| ladder | 4500 | 4461 | 0.141 (task mean 0.178) | 0.145 | 0.525 | 0.16 | 11 | 0/12 | 0.037 |
| ladder | 6000 | 5967 | 0.141 (task mean 0.189) | 0.145 | 0.631 | 0.16 | 12 | 0/12 | 0.000 |
| ladder | 9000 | 8960 | 0.282 (task mean 0.306) | 0.286 | 0.635 | 0.316 | 12 | 0/12 | 0.047 |
| ladder | 12000 | 11977 | 0.349 (task mean 0.37) | 0.353 | 0.635 | 0.382 | 13 | 0/12 | 0.022 |
| ladder | 18000 | 17965 | 0.365 (task mean 0.384) | 0.369 | 0.667 | 0.4 | 13 | 0/12 | 0.003 |
| named | 1500 | 1473 | 0.055 (task mean 0.071) | 0.063 | 0.38 | 0.062 | 8 | 0/12 | 0.037 |
| named | 3000 | 2974 | 0.157 (task mean 0.167) | 0.165 | 0.478 | 0.178 | 11 | 0/12 | 0.068 |
| named | 4500 | 4472 | 0.247 (task mean 0.255) | 0.251 | 0.502 | 0.28 | 12 | 0/12 | 0.060 |
| named | 6000 | 5976 | 0.329 (task mean 0.33) | 0.333 | 0.545 | 0.373 | 13 | 0/12 | 0.055 |
| named | 9000 | 8972 | 0.361 (task mean 0.37) | 0.365 | 0.722 | 0.409 | 13 | 0/12 | 0.011 |
| named | 12000 | 11973 | 0.369 (task mean 0.373) | 0.373 | 0.706 | 0.418 | 13 | 0/12 | 0.003 |
| named | 18000 | 17962 | 0.467 (task mean 0.471) | 0.471 | 0.718 | 0.516 | 13 | 0/12 | 0.016 |
| named+test | 1500 | 1213 | 0.055 (task mean 0.071) | 0.067 | 0.475 | 0.062 | 9 | 10/12 | 0.045 |
| named+test | 3000 | 2677 | 0.129 (task mean 0.14) | 0.137 | 0.463 | 0.147 | 10 | 10/12 | 0.051 |
| named+test | 4500 | 4189 | 0.216 (task mean 0.229) | 0.22 | 0.518 | 0.244 | 12 | 10/12 | 0.058 |
| named+test | 6000 | 5682 | 0.314 (task mean 0.311) | 0.318 | 0.596 | 0.356 | 13 | 10/12 | 0.066 |
| named+test | 9000 | 8670 | 0.357 (task mean 0.362) | 0.361 | 0.671 | 0.404 | 13 | 10/12 | 0.014 |
| named+test | 12000 | 11681 | 0.361 (task mean 0.364) | 0.365 | 0.694 | 0.409 | 13 | 10/12 | 0.001 |
| named+test | 18000 | 17687 | 0.463 (task mean 0.467) | 0.467 | 0.741 | 0.52 | 13 | 10/12 | 0.017 |
| named+call | 1500 | 1446 | 0.075 (task mean 0.099) | 0.09 | 0.475 | 0.084 | 9 | 10/12 | 0.052 |
| named+call | 3000 | 2946 | 0.145 (task mean 0.16) | 0.157 | 0.463 | 0.164 | 10 | 10/12 | 0.047 |
| named+call | 4500 | 4449 | 0.235 (task mean 0.254) | 0.243 | 0.518 | 0.267 | 12 | 10/12 | 0.060 |
| named+call | 6000 | 5959 | 0.325 (task mean 0.327) | 0.333 | 0.596 | 0.369 | 13 | 10/12 | 0.060 |
| named+call | 9000 | 8951 | 0.373 (task mean 0.384) | 0.38 | 0.671 | 0.422 | 13 | 10/12 | 0.016 |
| named+call | 12000 | 11939 | 0.373 (task mean 0.381) | 0.38 | 0.694 | 0.422 | 13 | 10/12 | 0.000 |
| named+call | 18000 | 17953 | 0.463 (task mean 0.467) | 0.467 | 0.741 | 0.52 | 13 | 10/12 | 0.015 |
| gold | 1500 | 1271 | 0.145 (task mean 0.166) | 0.145 | 0.404 | 0.147 | 12 | 0/12 | 0.114 |
| gold | 3000 | 2484 | 0.251 (task mean 0.274) | 0.251 | 0.561 | 0.262 | 13 | 0/12 | 0.087 |
| gold | 4500 | 3681 | 0.318 (task mean 0.343) | 0.329 | 0.647 | 0.338 | 13 | 0/12 | 0.056 |
| gold | 6000 | 5035 | 0.416 (task mean 0.437) | 0.42 | 0.71 | 0.449 | 13 | 0/12 | 0.072 |
| gold | 9000 | 6682 | 0.525 (task mean 0.538) | 0.533 | 0.8 | 0.551 | 13 | 0/12 | 0.066 |
| gold | 12000 | 7501 | 0.565 (task mean 0.562) | 0.569 | 0.816 | 0.596 | 13 | 0/12 | 0.049 |
| gold | 18000 | 8561 | 0.6 (task mean 0.588) | 0.604 | 0.816 | 0.627 | 13 | 0/12 | 0.033 |
| outline | 1500 | 1480 | 0.063 (task mean 0.079) | 0.071 | 0.408 | 0.067 | 8 | 0/12 | 0.043 |
| outline | 3000 | 2973 | 0.075 (task mean 0.091) | 0.082 | 0.408 | 0.08 | 10 | 0/12 | 0.008 |
| outline | 4500 | 4467 | 0.082 (task mean 0.099) | 0.098 | 0.522 | 0.089 | 10 | 0/12 | 0.005 |
| outline | 6000 | 5967 | 0.086 (task mean 0.102) | 0.102 | 0.561 | 0.093 | 11 | 0/12 | 0.003 |
| outline | 9000 | 8985 | 0.094 (task mean 0.11) | 0.11 | 0.682 | 0.102 | 12 | 0/12 | 0.003 |
| outline | 12000 | 11888 | 0.098 (task mean 0.113) | 0.114 | 0.796 | 0.107 | 13 | 0/12 | 0.001 |
| outline | 18000 | 16251 | 0.106 (task mean 0.123) | 0.122 | 0.839 | 0.116 | 13 | 0/12 | 0.002 |
| outline+named | 1500 | 1474 | 0.063 (task mean 0.087) | 0.082 | 0.612 | 0.071 | 9 | 0/12 | 0.043 |
| outline+named | 3000 | 2975 | 0.122 (task mean 0.135) | 0.137 | 0.592 | 0.133 | 10 | 0/12 | 0.039 |
| outline+named | 4500 | 4476 | 0.161 (task mean 0.18) | 0.176 | 0.659 | 0.178 | 12 | 0/12 | 0.026 |
| outline+named | 6000 | 5977 | 0.208 (task mean 0.222) | 0.216 | 0.592 | 0.231 | 12 | 0/12 | 0.031 |
| outline+named | 9000 | 8973 | 0.318 (task mean 0.326) | 0.329 | 0.71 | 0.356 | 13 | 0/12 | 0.037 |
| outline+named | 12000 | 11967 | 0.384 (task mean 0.396) | 0.392 | 0.706 | 0.431 | 13 | 0/12 | 0.022 |
| outline+named | 18000 | 17963 | 0.416 (task mean 0.435) | 0.42 | 0.788 | 0.467 | 13 | 0/12 | 0.005 |

## Hunks, slice `all`: n=52 tasks, 841 hunks (661 in non-test .py)

hunks in a seed file: 0.793; inside a symbol today's seed names: 0.474; seed.text max 1485 B; tasks changing an existing test file: 37, of which the changed test is in the seed's top 5: 20

| variant | budget B | mean bytes | hunks inside packed lines | any overlap | inside a named symbol | non-test .py hunks inside | tasks with >=1 | test file hit (tasks) | marginal cov per KB |
|---|---|---|---|---|---|---|---|---|---|
| bodies | 1500 | 1454 | 0.038 (task mean 0.061) | 0.04 | 0.04 | 0.041 | 18 | 0/37 | 0.026 |
| bodies | 3000 | 2949 | 0.088 (task mean 0.119) | 0.09 | 0.09 | 0.098 | 27 | 0/37 | 0.033 |
| bodies | 4500 | 4444 | 0.087 (task mean 0.127) | 0.088 | 0.088 | 0.091 | 25 | 0/37 | -0.001 |
| bodies | 6000 | 5941 | 0.153 (task mean 0.204) | 0.155 | 0.155 | 0.171 | 32 | 0/37 | 0.044 |
| bodies | 9000 | 8930 | 0.199 (task mean 0.239) | 0.2 | 0.2 | 0.228 | 34 | 0/37 | 0.015 |
| bodies | 12000 | 11942 | 0.247 (task mean 0.299) | 0.251 | 0.251 | 0.262 | 36 | 0/37 | 0.016 |
| bodies | 18000 | 17812 | 0.325 (task mean 0.352) | 0.328 | 0.328 | 0.339 | 37 | 0/37 | 0.013 |
| ladder | 1500 | 1467 | 0.03 (task mean 0.051) | 0.034 | 0.352 | 0.03 | 20 | 0/37 | 0.020 |
| ladder | 3000 | 2971 | 0.061 (task mean 0.101) | 0.065 | 0.397 | 0.061 | 27 | 0/37 | 0.021 |
| ladder | 4500 | 4466 | 0.1 (task mean 0.14) | 0.105 | 0.386 | 0.106 | 30 | 0/37 | 0.026 |
| ladder | 6000 | 5969 | 0.118 (task mean 0.165) | 0.124 | 0.416 | 0.127 | 33 | 0/37 | 0.012 |
| ladder | 9000 | 8959 | 0.193 (task mean 0.221) | 0.196 | 0.449 | 0.21 | 36 | 0/37 | 0.025 |
| ladder | 12000 | 11907 | 0.244 (task mean 0.28) | 0.249 | 0.479 | 0.25 | 39 | 0/37 | 0.017 |
| ladder | 18000 | 17730 | 0.27 (task mean 0.305) | 0.276 | 0.501 | 0.275 | 41 | 0/37 | 0.004 |
| named | 1500 | 1467 | 0.046 (task mean 0.072) | 0.051 | 0.306 | 0.053 | 24 | 0/37 | 0.031 |
| named | 3000 | 2970 | 0.093 (task mean 0.131) | 0.103 | 0.332 | 0.104 | 33 | 0/37 | 0.031 |
| named | 4500 | 4468 | 0.141 (task mean 0.175) | 0.15 | 0.413 | 0.165 | 34 | 0/37 | 0.032 |
| named | 6000 | 5972 | 0.188 (task mean 0.22) | 0.196 | 0.407 | 0.221 | 37 | 0/37 | 0.031 |
| named | 9000 | 8959 | 0.226 (task mean 0.255) | 0.233 | 0.492 | 0.257 | 38 | 0/37 | 0.013 |
| named | 12000 | 11905 | 0.268 (task mean 0.305) | 0.273 | 0.507 | 0.289 | 40 | 0/37 | 0.014 |
| named | 18000 | 17727 | 0.32 (task mean 0.349) | 0.328 | 0.526 | 0.34 | 42 | 0/37 | 0.009 |
| named+test | 1500 | 1248 | 0.043 (task mean 0.065) | 0.048 | 0.301 | 0.05 | 24 | 22/37 | 0.034 |
| named+test | 3000 | 2732 | 0.082 (task mean 0.122) | 0.09 | 0.347 | 0.091 | 31 | 22/37 | 0.026 |
| named+test | 4500 | 4237 | 0.128 (task mean 0.165) | 0.137 | 0.404 | 0.15 | 33 | 22/37 | 0.031 |
| named+test | 6000 | 5730 | 0.183 (task mean 0.215) | 0.19 | 0.424 | 0.216 | 38 | 22/37 | 0.037 |
| named+test | 9000 | 8725 | 0.222 (task mean 0.25) | 0.229 | 0.482 | 0.254 | 38 | 22/37 | 0.013 |
| named+test | 12000 | 11654 | 0.26 (task mean 0.296) | 0.266 | 0.502 | 0.284 | 40 | 22/37 | 0.013 |
| named+test | 18000 | 17547 | 0.319 (task mean 0.348) | 0.327 | 0.539 | 0.342 | 42 | 22/37 | 0.010 |
| named+call | 1500 | 1405 | 0.051 (task mean 0.077) | 0.061 | 0.301 | 0.061 | 24 | 22/37 | 0.036 |
| named+call | 3000 | 2907 | 0.089 (task mean 0.132) | 0.103 | 0.347 | 0.1 | 31 | 22/37 | 0.025 |
| named+call | 4500 | 4409 | 0.137 (task mean 0.176) | 0.15 | 0.404 | 0.16 | 33 | 22/37 | 0.032 |
| named+call | 6000 | 5900 | 0.189 (task mean 0.224) | 0.201 | 0.424 | 0.224 | 38 | 22/37 | 0.035 |
| named+call | 9000 | 8899 | 0.229 (task mean 0.261) | 0.241 | 0.482 | 0.263 | 38 | 22/37 | 0.013 |
| named+call | 12000 | 11825 | 0.266 (task mean 0.305) | 0.278 | 0.502 | 0.292 | 40 | 22/37 | 0.013 |
| named+call | 18000 | 17723 | 0.321 (task mean 0.354) | 0.332 | 0.539 | 0.345 | 42 | 22/37 | 0.009 |
| gold | 1500 | 1039 | 0.099 (task mean 0.119) | 0.105 | 0.328 | 0.109 | 35 | 0/37 | 0.095 |
| gold | 3000 | 2078 | 0.183 (task mean 0.231) | 0.188 | 0.432 | 0.203 | 44 | 0/37 | 0.081 |
| gold | 4500 | 2997 | 0.245 (task mean 0.293) | 0.257 | 0.482 | 0.272 | 45 | 0/37 | 0.067 |
| gold | 6000 | 4146 | 0.313 (task mean 0.383) | 0.32 | 0.558 | 0.352 | 47 | 0/37 | 0.059 |
| gold | 9000 | 5526 | 0.389 (task mean 0.448) | 0.395 | 0.585 | 0.425 | 47 | 0/37 | 0.055 |
| gold | 12000 | 6544 | 0.436 (task mean 0.479) | 0.445 | 0.644 | 0.483 | 47 | 0/37 | 0.046 |
| gold | 18000 | 7836 | 0.495 (task mean 0.512) | 0.499 | 0.671 | 0.531 | 47 | 0/37 | 0.046 |
| outline | 1500 | 1473 | 0.037 (task mean 0.04) | 0.05 | 0.37 | 0.039 | 19 | 0/37 | 0.025 |
| outline | 3000 | 2972 | 0.043 (task mean 0.045) | 0.056 | 0.42 | 0.045 | 22 | 0/37 | 0.004 |
| outline | 4500 | 4470 | 0.046 (task mean 0.047) | 0.063 | 0.464 | 0.048 | 22 | 0/37 | 0.002 |
| outline | 6000 | 5940 | 0.048 (task mean 0.048) | 0.064 | 0.477 | 0.05 | 23 | 0/37 | 0.001 |
| outline | 9000 | 8789 | 0.051 (task mean 0.05) | 0.07 | 0.547 | 0.054 | 25 | 0/37 | 0.001 |
| outline | 12000 | 11536 | 0.059 (task mean 0.056) | 0.084 | 0.648 | 0.065 | 28 | 0/37 | 0.003 |
| outline | 18000 | 15432 | 0.068 (task mean 0.066) | 0.094 | 0.69 | 0.07 | 31 | 0/37 | 0.002 |
| outline+named | 1500 | 1473 | 0.042 (task mean 0.06) | 0.057 | 0.444 | 0.048 | 21 | 0/37 | 0.029 |
| outline+named | 3000 | 2969 | 0.081 (task mean 0.101) | 0.1 | 0.509 | 0.088 | 32 | 0/37 | 0.026 |
| outline+named | 4500 | 4472 | 0.103 (task mean 0.145) | 0.124 | 0.555 | 0.107 | 37 | 0/37 | 0.015 |
| outline+named | 6000 | 5975 | 0.124 (task mean 0.156) | 0.14 | 0.539 | 0.138 | 37 | 0/37 | 0.014 |
| outline+named | 9000 | 8970 | 0.182 (task mean 0.208) | 0.201 | 0.591 | 0.204 | 37 | 0/37 | 0.019 |
| outline+named | 12000 | 11968 | 0.216 (task mean 0.253) | 0.234 | 0.595 | 0.244 | 40 | 0/37 | 0.011 |
| outline+named | 18000 | 17953 | 0.259 (task mean 0.285) | 0.273 | 0.637 | 0.287 | 40 | 0/37 | 0.007 |

## Pre-first-edit reads and searches, slice `held_out`: tasks ['T074', 'T077', 'T084'], 31 code units (file named by the seed today: 23)

| variant | budget | answered | hit (any line) | reads answered | searches answered | calls fully answered |
|---|---|---|---|---|---|---|
| bodies | 1500 | 0/31 | 6 | 0/20 | 0/11 | 0/18 |
| bodies | 3000 | 0/31 | 9 | 0/20 | 0/11 | 0/18 |
| bodies | 4500 | 0/31 | 7 | 0/20 | 0/11 | 0/18 |
| bodies | 6000 | 0/31 | 8 | 0/20 | 0/11 | 0/18 |
| bodies | 9000 | 1/31 | 9 | 1/20 | 0/11 | 0/18 |
| bodies | 12000 | 0/31 | 9 | 0/20 | 0/11 | 0/18 |
| bodies | 18000 | 3/31 | 11 | 3/20 | 0/11 | 0/18 |
| ladder | 1500 | 0/31 | 10 | 0/20 | 0/11 | 0/18 |
| ladder | 3000 | 0/31 | 11 | 0/20 | 0/11 | 0/18 |
| ladder | 4500 | 0/31 | 10 | 0/20 | 0/11 | 0/18 |
| ladder | 6000 | 0/31 | 13 | 0/20 | 0/11 | 0/18 |
| ladder | 9000 | 1/31 | 14 | 1/20 | 0/11 | 0/18 |
| ladder | 12000 | 1/31 | 14 | 1/20 | 0/11 | 0/18 |
| ladder | 18000 | 3/31 | 13 | 3/20 | 0/11 | 0/18 |
| named | 1500 | 0/31 | 9 | 0/20 | 0/11 | 0/18 |
| named | 3000 | 1/31 | 14 | 1/20 | 0/11 | 0/18 |
| named | 4500 | 2/31 | 14 | 2/20 | 0/11 | 0/18 |
| named | 6000 | 2/31 | 11 | 2/20 | 0/11 | 0/18 |
| named | 9000 | 5/31 | 16 | 5/20 | 0/11 | 0/18 |
| named | 12000 | 6/31 | 17 | 6/20 | 0/11 | 0/18 |
| named | 18000 | 7/31 | 18 | 7/20 | 0/11 | 1/18 |
| named+test | 1500 | 0/31 | 9 | 0/20 | 0/11 | 0/18 |
| named+test | 3000 | 1/31 | 14 | 1/20 | 0/11 | 0/18 |
| named+test | 4500 | 2/31 | 14 | 2/20 | 0/11 | 0/18 |
| named+test | 6000 | 2/31 | 14 | 2/20 | 0/11 | 0/18 |
| named+test | 9000 | 5/31 | 16 | 5/20 | 0/11 | 0/18 |
| named+test | 12000 | 6/31 | 17 | 6/20 | 0/11 | 0/18 |
| named+test | 18000 | 7/31 | 18 | 7/20 | 0/11 | 1/18 |
| named+call | 1500 | 0/31 | 13 | 0/20 | 0/11 | 0/18 |
| named+call | 3000 | 1/31 | 16 | 1/20 | 0/11 | 0/18 |
| named+call | 4500 | 2/31 | 17 | 2/20 | 0/11 | 0/18 |
| named+call | 6000 | 2/31 | 17 | 2/20 | 0/11 | 0/18 |
| named+call | 9000 | 5/31 | 18 | 5/20 | 0/11 | 0/18 |
| named+call | 12000 | 6/31 | 18 | 6/20 | 0/11 | 0/18 |
| named+call | 18000 | 7/31 | 18 | 7/20 | 0/11 | 1/18 |
| gold | 1500 | 0/31 | 10 | 0/20 | 0/11 | 0/18 |
| gold | 3000 | 1/31 | 10 | 1/20 | 0/11 | 0/18 |
| gold | 4500 | 1/31 | 10 | 1/20 | 0/11 | 0/18 |
| gold | 6000 | 3/31 | 11 | 3/20 | 0/11 | 0/18 |
| gold | 9000 | 3/31 | 9 | 3/20 | 0/11 | 0/18 |
| gold | 12000 | 3/31 | 11 | 3/20 | 0/11 | 0/18 |
| gold | 18000 | 3/31 | 11 | 3/20 | 0/11 | 0/18 |
| outline | 1500 | 0/31 | 9 | 0/20 | 0/11 | 0/18 |
| outline | 3000 | 0/31 | 15 | 0/20 | 0/11 | 0/18 |
| outline | 4500 | 0/31 | 15 | 0/20 | 0/11 | 0/18 |
| outline | 6000 | 0/31 | 15 | 0/20 | 0/11 | 0/18 |
| outline | 9000 | 0/31 | 21 | 0/20 | 0/11 | 0/18 |
| outline | 12000 | 0/31 | 22 | 0/20 | 0/11 | 0/18 |
| outline | 18000 | 0/31 | 23 | 0/20 | 0/11 | 0/18 |
| outline+named | 1500 | 0/31 | 13 | 0/20 | 0/11 | 0/18 |
| outline+named | 3000 | 0/31 | 18 | 0/20 | 0/11 | 0/18 |
| outline+named | 4500 | 1/31 | 16 | 1/20 | 0/11 | 0/18 |
| outline+named | 6000 | 2/31 | 19 | 2/20 | 0/11 | 0/18 |
| outline+named | 9000 | 2/31 | 19 | 2/20 | 0/11 | 0/18 |
| outline+named | 12000 | 2/31 | 19 | 2/20 | 0/11 | 0/18 |
| outline+named | 18000 | 5/31 | 22 | 5/20 | 0/11 | 0/18 |

## Pre-first-edit reads and searches, slice `all`: tasks ['T057', 'T060', 'T061', 'T074', 'T077', 'T084'], 71 code units (file named by the seed today: 43)

| variant | budget | answered | hit (any line) | reads answered | searches answered | calls fully answered |
|---|---|---|---|---|---|---|
| bodies | 1500 | 0/71 | 11 | 0/37 | 0/34 | 0/34 |
| bodies | 3000 | 0/71 | 13 | 0/37 | 0/34 | 0/34 |
| bodies | 4500 | 0/71 | 10 | 0/37 | 0/34 | 0/34 |
| bodies | 6000 | 0/71 | 14 | 0/37 | 0/34 | 0/34 |
| bodies | 9000 | 1/71 | 16 | 1/37 | 0/34 | 0/34 |
| bodies | 12000 | 1/71 | 15 | 1/37 | 0/34 | 0/34 |
| bodies | 18000 | 4/71 | 20 | 4/37 | 0/34 | 0/34 |
| ladder | 1500 | 0/71 | 18 | 0/37 | 0/34 | 0/34 |
| ladder | 3000 | 0/71 | 20 | 0/37 | 0/34 | 0/34 |
| ladder | 4500 | 0/71 | 18 | 0/37 | 0/34 | 0/34 |
| ladder | 6000 | 0/71 | 22 | 0/37 | 0/34 | 0/34 |
| ladder | 9000 | 1/71 | 24 | 1/37 | 0/34 | 0/34 |
| ladder | 12000 | 2/71 | 23 | 2/37 | 0/34 | 0/34 |
| ladder | 18000 | 4/71 | 25 | 4/37 | 0/34 | 0/34 |
| named | 1500 | 0/71 | 17 | 0/37 | 0/34 | 0/34 |
| named | 3000 | 1/71 | 23 | 1/37 | 0/34 | 0/34 |
| named | 4500 | 2/71 | 24 | 2/37 | 0/34 | 0/34 |
| named | 6000 | 2/71 | 22 | 2/37 | 0/34 | 0/34 |
| named | 9000 | 7/71 | 25 | 7/37 | 0/34 | 1/34 |
| named | 12000 | 8/71 | 28 | 8/37 | 0/34 | 1/34 |
| named | 18000 | 9/71 | 30 | 9/37 | 0/34 | 2/34 |
| named+test | 1500 | 0/71 | 14 | 0/37 | 0/34 | 0/34 |
| named+test | 3000 | 1/71 | 22 | 1/37 | 0/34 | 0/34 |
| named+test | 4500 | 2/71 | 23 | 2/37 | 0/34 | 0/34 |
| named+test | 6000 | 2/71 | 24 | 2/37 | 0/34 | 0/34 |
| named+test | 9000 | 6/71 | 27 | 6/37 | 0/34 | 1/34 |
| named+test | 12000 | 8/71 | 28 | 8/37 | 0/34 | 1/34 |
| named+test | 18000 | 9/71 | 30 | 9/37 | 0/34 | 2/34 |
| named+call | 1500 | 0/71 | 22 | 0/37 | 0/34 | 0/34 |
| named+call | 3000 | 1/71 | 28 | 1/37 | 0/34 | 0/34 |
| named+call | 4500 | 2/71 | 30 | 2/37 | 0/34 | 0/34 |
| named+call | 6000 | 2/71 | 31 | 2/37 | 0/34 | 0/34 |
| named+call | 9000 | 6/71 | 32 | 6/37 | 0/34 | 1/34 |
| named+call | 12000 | 8/71 | 32 | 8/37 | 0/34 | 1/34 |
| named+call | 18000 | 9/71 | 34 | 9/37 | 0/34 | 2/34 |
| gold | 1500 | 0/71 | 16 | 0/37 | 0/34 | 0/34 |
| gold | 3000 | 2/71 | 17 | 2/37 | 0/34 | 0/34 |
| gold | 4500 | 2/71 | 17 | 2/37 | 0/34 | 0/34 |
| gold | 6000 | 5/71 | 16 | 5/37 | 0/34 | 0/34 |
| gold | 9000 | 5/71 | 16 | 5/37 | 0/34 | 0/34 |
| gold | 12000 | 6/71 | 19 | 6/37 | 0/34 | 0/34 |
| gold | 18000 | 6/71 | 19 | 6/37 | 0/34 | 0/34 |
| outline | 1500 | 0/71 | 20 | 0/37 | 0/34 | 0/34 |
| outline | 3000 | 0/71 | 33 | 0/37 | 0/34 | 0/34 |
| outline | 4500 | 0/71 | 34 | 0/37 | 0/34 | 0/34 |
| outline | 6000 | 0/71 | 34 | 0/37 | 0/34 | 0/34 |
| outline | 9000 | 0/71 | 41 | 0/37 | 0/34 | 0/34 |
| outline | 12000 | 1/71 | 43 | 0/37 | 1/34 | 0/34 |
| outline | 18000 | 1/71 | 45 | 0/37 | 1/34 | 0/34 |
| outline+named | 1500 | 0/71 | 20 | 0/37 | 0/34 | 0/34 |
| outline+named | 3000 | 0/71 | 31 | 0/37 | 0/34 | 0/34 |
| outline+named | 4500 | 1/71 | 29 | 1/37 | 0/34 | 0/34 |
| outline+named | 6000 | 2/71 | 38 | 2/37 | 0/34 | 0/34 |
| outline+named | 9000 | 2/71 | 40 | 2/37 | 0/34 | 0/34 |
| outline+named | 12000 | 2/71 | 40 | 2/37 | 0/34 | 0/34 |
| outline+named | 18000 | 7/71 | 43 | 7/37 | 0/34 | 1/34 |

## Per task (named+test at 6000 B)

| task | held out | hunks | in seed files | today reach | cov | reach | bytes | full/sig | tests linked | test hit | top symbols |
|---|---|---|---|---|---|---|---|---|---|---|---|
| T006 | False | 1 | 1 | 0 | 0 | 0 | 5914 | 3/5 | tests/test_agents.py | - (changed: -) | tests/test_team.py:CommandLine.test_from_the_password_to_a_finished_run.ham; tests/test_team.py:ServedCode.test_joining_with_an_address_and_a_password_and_working_through_the_hub_alone.ham; hamstercule/cli.py:cmd_hub |
| T008 | False | 23 | 23 | 13 | 1 | 2 | 5679 | 2/1 | tests/test_agents.py, tests/test_board.py, tests/test_fix_b.py | - (changed: -) | plan.md:Hamstercule: autonomous runs, a plan.md-first loop, hardenin; INFO.md:Use; plan.md:M1: Hardening and agents that never ask for permission |
| T002 | False | 13 | 13 | 8 | 2 | 3 | 5974 | 2/2 |  | - (changed: tests/run.py, tests/test_board.py, tests/test_fix_e.py, tests/test_provenance.py, tests/test_team.py) | tests/test_team.py:Shared.test_one_owner_cannot_corner_the_tasks; tests/test_team.py:Shared.test_a_round_and_the_board_share_one_table_and_one_way_of_working; tests/test_provenance.py:Provenance.test_shared_words_reach_agents_fenced_with_who_wrote_them_and_their_trust |
| T009 | False | 6 | 6 | 3 | 0 | 1 | 5727 | 3/3 | tests/test_agents.py, tests/test_board.py, tests/test_fix_d.py | - (changed: -) | hamstercule/board.py:run_check; INFO.md:config.toml:  [board.checks] tests = "python3 -m pytest -q"; INFO.md:Use |
| T004 | False | 16 | 1 | 1 | 0 | 1 | 5900 | 1/5 | tests/test_agents.py | - (changed: tests/test_compute_cluster.py) | INFO.md:A compute cluster; plan.md:M4: Cluster compute; plan.md:Architecture & Key Decisions |
| T010 | False | 8 | 7 | 6 | 3 | 3 | 5949 | 2/3 | tests/test_fix_e.py | - (changed: tests/test_compute_cluster.py) | hamstercule/render.py:compute_text; ONBOARDING.md:4. How the work goes; INFO.md:A compute cluster |
| T012 | False | 18 | 8 | 8 | 0 | 0 | 5809 | 1/8 | tests/test_agents.py, tests/test_compute_cluster.py | - (changed: -) | plan.md:M4: Cluster compute; ONBOARDING.md:4. How the work goes; tests/test_compute_cluster.py:Placement |
| T007 | False | 11 | 2 | 2 | 2 | 2 | 5573 | 2/4 | tests/test_agents.py, tests/test_rounds.py | tests/test_rounds.py (changed: tests/test_handoffs.py, tests/test_prompts.py, tests/test_rounds.py) | hamstercule/ws.py:find_root; INFO.md:Limits; INFO.md:config.toml:  [board.checks] tests = "python3 -m pytest -q" |
| T015 | False | 9 | 0 | 0 | 0 | 0 | 5668 | 3/1 | tests/test_agents.py, tests/test_fix_d.py, tests/test_rounds.py | - (changed: tests/test_http.py) | tests/test_fix_f.py:Integrations.test_the_first_backup_is_kept_and_a_linked_settings_file_stays_a_link; tests/test_fix_f.py:Integrations; hamstercule/ws.py:mode_of |
| T019 | False | 2 | 2 | 2 | 2 | 2 | 5704 | 4/1 | tests/test_agents.py, tests/test_board.py | - (changed: tests/test_compute_cluster.py) | tests/test_compute_cluster.py:Cluster.test_two_light_jobs_overlap_and_status_shows_slots; hamstercule/node.py:Node.http; hamstercule/hub.py:Turn.state |
| T018 | False | 12 | 7 | 2 | 1 | 3 | 5919 | 2/7 | tests/test_agents.py, tests/test_board.py | - (changed: tests/test_team.py) | hamstercule/hub.py:github_repo; hamstercule/hub.py:set_mirror; hamstercule/hub.py:Hub.track_upstream |
| T022 | False | 9 | 8 | 8 | 5 | 8 | 5665 | 6/3 | tests/test_agents.py, tests/test_board.py | tests/test_board.py (changed: tests/test_board.py) | hamstercule/node.py:Node.question; hamstercule/node.py:Node.drop; hamstercule/node.py:Node.unlink |
| T021 | False | 3 | 2 | 0 | 0 | 0 | 5702 | 3/10 | tests/test_agents.py, tests/test_rounds.py | - (changed: tests/test_board.py) | hamstercule/drive.py:task_model; hamstercule/ws.py:load_config; hamstercule/drive.py:command |
| T025 | False | 17 | 15 | 11 | 1 | 3 | 5691 | 1/4 | tests/test_agents.py, tests/test_rounds.py | tests/test_agents.py (changed: tests/test_agents.py) | INFO.md:Any coding agent; INFO.md:config.toml:  [board.checks] tests = "python3 -m pytest -q"; INFO.md:A compute cluster |
| T017 | False | 32 | 20 | 8 | 0 | 2 | 5718 | 2/8 | tests/test_agents.py, tests/test_compute_cluster.py, tests/test_fix_a.py | tests/test_compute_cluster.py (changed: tests/test_compute_cluster.py) | hamstercule/cli.py:main; ONBOARDING.md:4. How the work goes; tests/test_compute_cluster.py:Placement |
| T027 | False | 6 | 6 | 3 | 1 | 1 | 5939 | 3/1 | tests/test_board.py | - (changed: tests/test_team.py) | hamstercule/hub.py:set_mirror; hamstercule/hub.py:Hub.pull_request; README.md:Follow it |
| T026 | False | 3 | 3 | 3 | 0 | 3 | 5980 | 2/3 | tests/test_fix_a.py, tests/test_fix_e.py | - (changed: -) | hamstercule/render.py:status_text; hamstercule/httpd.py:status_json; hamstercule/httpd.py:status_html |
| T028 | False | 2 | 2 | 2 | 2 | 2 | 5911 | 2/2 | tests/test_board.py | - (changed: -) | hamstercule/gitio.py:strip_workspace; hamstercule/hub.py:Hub.track_upstream; hamstercule/hub.py:Hub |
| T013 | False | 35 | 5 | 0 | 0 | 0 | 5963 | 2/11 |  | - (changed: tests/test_compute_cluster.py) | tests/test_team.py:ServedCode.test_joining_with_an_address_and_a_password_and_working_through_the_hub_alone; tests/test_team.py:ServedCode; tests/test_team.py:OneMachine.test_one_command_serves_a_run_and_works_it_with_local_agents |
| T020 | False | 36 | 32 | 25 | 6 | 18 | 5789 | 4/4 | tests/test_board.py, tests/test_fix_e.py | - (changed: tests/test_handoffs.py, tests/test_prompts.py) | hamstercule/board.py:prompt; hamstercule/render.py:closing; hamstercule/render.py:compute_text |
| T041 | False | 2 | 2 | 1 | 1 | 1 | 5588 | 4/4 | tests/test_board.py, tests/test_compute_cluster.py | tests/test_compute_cluster.py (changed: tests/test_compute_cluster.py) | hamstercule/selfupdate.py:unmovable; hamstercule/gitio.py:git_rc; hamstercule/selfupdate.py:Follow |
| T035 | False | 11 | 6 | 2 | 2 | 2 | 5817 | 2/3 | tests/test_board.py, tests/test_fix_a.py | - (changed: -) | hamstercule/web.py:fetch; hamstercule/prompts/_sources.md:Reading X, Hacker News, Reddit and YouTube; INFO.md:Outside sources: X, Hacker News, Reddit, YouTube |
| T034 | False | 22 | 16 | 0 | 8 | 10 | 5805 | 3/7 | tests/test_board.py, tests/test_rounds.py | - (changed: tests/test_board_more.py) | hamstercule/board.py:step; hamstercule/board.py:plans; hamstercule/board.py:task |
| T042 | False | 4 | 4 | 4 | 1 | 4 | 5613 | 2/4 | tests/test_agents.py, tests/test_board.py, tests/test_rounds.py | - (changed: -) | hamstercule/board.py:rows; hamstercule/cli.py:cmd_task; hamstercule/board.py:task |
| T036 | False | 13 | 12 | 12 | 10 | 13 | 5764 | 3/4 | tests/test_board.py, tests/test_board_more.py | tests/test_board_more.py (changed: tests/test_board_more.py) | hamstercule/board.py:prompt; hamstercule/loop.py:loop_body; hamstercule/prompts/board_scout.md:What to do |
| T044 | False | 4 | 1 | 0 | 0 | 0 | 5809 | 2/4 | tests/test_agents.py, tests/test_rounds.py | - (changed: tests/test_team.py) | tests/test_agents.py:Discord.Fake.__init__; hamstercule/cli.py:cmd_up; tests/test_agents.py:Discord.Fake |
| T037 | False | 59 | 27 | 15 | 3 | 16 | 5703 | 4/8 | tests/test_board.py, tests/test_board_more.py | tests/test_board.py (changed: tests/fake_agent.py, tests/test_board.py, tests/test_team.py) | hamstercule/board.py:plans; hamstercule/board.py:plan_body; hamstercule/hub.py:Hub.advance |
| T038 | False | 11 | 11 | 5 | 1 | 6 | 5895 | 3/7 | tests/test_board_more.py | - (changed: -) | INFO.md:Hamstercule: the full reference; hamstercule/loop.py:loop_body; hamstercule/loop.py:loops |
| T045 | False | 4 | 1 | 0 | 0 | 0 | 5719 | 3/6 | tests/test_board.py, tests/test_compute_cluster.py | - (changed: -) | hamstercule/board.py:within_quota; tests/test_board_more.py:CheckFlagged.test_an_intake_agent_may_flag_its_check_too; hamstercule/board.py:check_steer |
| T046 | False | 28 | 24 | 0 | 0 | 0 | 5413 | 3/4 | tests/test_board.py, tests/test_compute_cluster.py, tests/test_fix_a.py | - (changed: -) | hamstercule/board.py:scout_due; hamstercule/board.py:held_research; hamstercule/hub.py:register_check |
| T049 | False | 1 | 1 | 0 | 0 | 0 | 5615 | 4/2 | tests/test_agents.py, tests/test_board.py, tests/test_fix_a.py | - (changed: -) | hamstercule/cli.py:cmd_hooks; deploy/README.md:The quick way; deploy/README.md:Day to day |
| T048 | False | 34 | 29 | 23 | 8 | 23 | 5727 | 3/5 | tests/test_agents.py, tests/test_board.py | tests/test_agents.py (changed: tests/test_agents.py, tests/test_progress.py, tests/test_stream.py) | hamstercule/hub.py:Hub; tests/test_board.py:Hub; hamstercule/node.py:Node.serve |
| T057 | False | 5 | 3 | 3 | 0 | 3 | 5675 | 1/8 | tests/test_agents.py, tests/test_board.py | - (changed: tests/test_team.py) | hamstercule/cli.py:cmd_join; INFO.md:Limits; INFO.md:a member: the line from the invite (installs ham, checks Tai |
| T061 | False | 4 | 4 | 2 | 1 | 2 | 5593 | 5/3 | tests/test_agents.py, tests/test_board.py, tests/test_fix_d.py | - (changed: -) | hamstercule/instructions.py:write; hamstercule/instructions.py:unchanged; hamstercule/instructions.py:keep_out |
| T060 | False | 13 | 9 | 5 | 1 | 3 | 5608 | 5/2 | tests/test_board.py, tests/test_fix_e.py, tests/test_rounds.py, tests/test_seed.py | tests/test_seed.py (changed: tests/test_seed.py) | hamstercule/seed.py:choose; hamstercule/seed.py:text; hamstercule/render.py:lessons_text |
| T065 | False | 14 | 14 | 8 | 4 | 6 | 5639 | 7/5 | tests/test_agents.py, tests/test_board.py, tests/test_board_more.py | - (changed: -) | tests/test_stream.py:Parsing.test_a_call_repeated_with_the_same_result_three_times_in_five_is_a_loop.run; tests/test_stream.py:Team.test_a_session_cut_off_by_a_crash_is_carried_on_and_no_other.run; tests/test_stream.py:Team.test_an_urgent_note_goes_to_a_streaming_program_and_the_hook_otherwise.run |
| T058 | False | 28 | 21 | 19 | 1 | 19 | 5680 | 1/12 | tests/test_agents.py, tests/test_board.py, tests/test_team.py | tests/test_agents.py (changed: tests/test_agents.py) | tests/test_agents.py:Programs.test_a_node_out_of_usage_hands_its_task_back_and_takes_no_more_until_the_reset; hamstercule/node.py:Node.serve; hamstercule/hub.py:Hub.on_release |
| T063 | False | 20 | 20 | 10 | 4 | 7 | 5696 | 4/1 | tests/test_board.py, tests/test_fix_e.py, tests/test_stream.py | tests/test_stream.py (changed: tests/test_stream.py) | hamstercule/stream.py:brief; hamstercule/stream.py:scrub; hamstercule/stream.py:Stream.on_claude |
| T064 | False | 47 | 47 | 35 | 3 | 36 | 5581 | 6/6 | tests/test_agents.py, tests/test_board.py, tests/test_stream.py, tests/test_team.py | tests/test_stream.py (changed: tests/test_stream.py) | hamstercule/hub.py:measure; hamstercule/stream.py:Activity.counts; hamstercule/stream.py:Activity.take |
| T074 | True | 10 | 10 | 5 | 6 | 7 | 5728 | 3/4 | tests/test_board.py, tests/test_stream.py, tests/test_team.py | tests/test_stream.py (changed: tests/test_stream.py) | hamstercule/stream.py:replay; hamstercule/stream.py:main; tests/run.py:main |
| T077 | True | 17 | 17 | 14 | 1 | 14 | 5694 | 4/4 | tests/test_board.py, tests/test_metrics.py | tests/test_metrics.py (changed: tests/test_metrics.py) | hamstercule/hub.py:measure; hamstercule/metrics.py:agents.totals; hamstercule/metrics.py:agent_lines |
| T078 | True | 6 | 6 | 1 | 1 | 1 | 5704 | 2/8 | tests/test_board.py, tests/test_metrics.py, tests/test_stream.py | tests/test_metrics.py (changed: tests/test_metrics.py) | tests/test_stream.py:program; hamstercule/metrics.py:agent_lines; hamstercule/hub.py:init |
| T075 | True | 36 | 36 | 12 | 12 | 23 | 5720 | 4/5 | tests/test_board.py, tests/test_stream.py, tests/test_team.py | tests/test_stream.py (changed: tests/test_stream.py) | hamstercule/stream.py:_scan; hamstercule/stream.py:_commands; hamstercule/stream.py:_stage |
| T076 | True | 22 | 22 | 17 | 8 | 12 | 5767 | 4/3 | tests/test_fix_e.py, tests/test_stream.py | tests/test_stream.py (changed: tests/test_stream.py) | hamstercule/stream.py:_commands; hamstercule/stream.py:_program; hamstercule/stream.py:shell_kinds |
| T081 | True | 25 | 25 | 17 | 11 | 17 | 5616 | 3/3 | tests/test_compute_cluster.py, tests/test_stream.py, tests/test_team.py | - (changed: -) | hamstercule/selfupdate.py:Follow; hamstercule/selfupdate.py:Keep; hamstercule/selfupdate.py:trial |
| T082 | True | 24 | 24 | 11 | 6 | 9 | 5590 | 3/4 | tests/test_agents.py, tests/test_board.py, tests/test_fix_a.py, tests/test_node_update.py | tests/test_node_update.py (changed: tests/test_node_update.py) | hamstercule/selfupdate.py:Follow; hamstercule/httpd.py:make_handler.Handler.do_GET; hamstercule/selfupdate.py:Follow.bundle_path |
| T087 | True | 29 | 29 | 20 | 8 | 22 | 5729 | 4/5 | tests/test_agents.py, tests/test_board.py, tests/test_codemap.py | tests/test_codemap.py (changed: tests/test_codemap.py) | hamstercule/codemap.py:build; hamstercule/hub.py:Hub.cfg; hamstercule/codemap.py:_parse_python |
| T088 | True | 14 | 14 | 4 | 6 | 8 | 5635 | 5/3 | tests/test_agents.py, tests/test_board.py, tests/test_fix_d.py, tests/test_seed.py | tests/test_seed.py (changed: tests/test_seed.py) | hamstercule/seed.py:rank; hamstercule/seed.py:BM25; hamstercule/seed.py:rrf |
| T089 | True | 15 | 14 | 8 | 6 | 8 | 5619 | 1/5 | tests/test_board.py, tests/test_fix_d.py, tests/test_metrics.py, tests/test_rounds.py | - (changed: tests/test_seed.py) | hamstercule/board.py:issue; hamstercule/instructions.py:write; hamstercule/metrics.py:arms_of |
| T083 | True | 34 | 34 | 26 | 11 | 16 | 5681 | 3/1 | tests/test_agents.py, tests/test_node_update.py, tests/test_team.py | tests/test_node_update.py (changed: tests/test_node_update.py) | hamstercule/cli.py:cmd_agent; hamstercule/node.py:Node.serve; hamstercule/node.py:Pool |
| T085 | True | 14 | 12 | 9 | 1 | 9 | 5672 | 6/4 | tests/test_agents.py, tests/test_board.py, tests/test_node_update.py | tests/test_node_update.py (changed: tests/test_node_update.py) | hamstercule/hub.py:Hub.record_code; hamstercule/hub.py:Hub.node_codes; hamstercule/selfupdate.py:Keep.commit |
| T084 | True | 9 | 9 | 6 | 3 | 6 | 5714 | 3/6 | tests/test_board.py, tests/test_fix_e.py, tests/test_team.py | - (changed: tests/test_node_update.py) | hamstercule/node.py:Node.prepare; hamstercule/board.py:prompt; hamstercule/render.py:prompt |

## Logs

- T057 (saved log): calls 14, first edit at call 6, pre-edit calls 6, units {'code/search': 9, 'nav': 1, 'code/read': 4}
- T060 (saved log): calls 12, first edit at call 6, pre-edit calls 6, units {'code/search': 11, 'code/read': 8, 'other': 7, 'nav': 1}
- T061 (saved log): calls 13, first edit at call 6, pre-edit calls 6, units {'code/read': 5, 'nav': 5, 'other': 3, 'workspace': 2, 'code/search': 3}
- T074 (saved log): calls 13, first edit at call 6, pre-edit calls 6, units {'code/search': 3, 'code/read': 11}
- T077 (saved log): calls 12, first edit at call 6, pre-edit calls 6, units {'code/read': 5, 'other': 5, 'code/search': 4}
- T084 (live v2 heartbeats (partial: last 6 calls per beat, cut at ~100 chars)): calls None, first edit at call 13, pre-edit calls 6, units {'code/read': 4, 'code/search': 4}
