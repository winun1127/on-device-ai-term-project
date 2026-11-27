Medians; see each <name>.<backend>.json for conditions.

| model | backend | file MB | TTFT s | prefill tok/s | decode tok/s | peak RAM MB | prompt tok | output tok | runs |
|---|---|---|---|---|---|---|---|---|---|
| r3-kd-int4 | cpu | 1190 | 33.19 | 35.0 | 9.54 | 2420 | 1157 | 30 | 10 |
| r3-kd-int4 | gpu | 1190 | 12.34 | 95.5 | 9.88 | 1348 | 1157 | 30 | 10 |
| r3-kd-int8 | cpu | 2128 | 26.30 | 44.2 | 7.96 | 3220 | 1157 | 30 | 10 |
| r3-kd-int8 | gpu | 2128 | 14.80 | 78.7 | 11.73 | 1087 | 1157 | 30 | 10 |
| r3-qat-int4 | cpu | 1190 | 33.42 | 34.7 | 9.32 | 2353 | 1157 | 30 | 10 |
| r3-qat-int4 | gpu | 1190 | 11.80 | 99.3 | 11.79 | 1356 | 1157 | 30 | 10 |
| tuned-base-int4 | cpu | 2270 | 54.16 | 21.4 | 6.13 | 3793 | 1157 | 30 | 10 |
| tuned-base-int4 | gpu | 2270 | 25.45 | 45.7 | 6.85 | 1892 | 1157 | 30 | 10 |
