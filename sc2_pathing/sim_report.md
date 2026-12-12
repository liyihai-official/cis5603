# 模拟器 vs SC2 实测（种子 11）

每格是 **实测 / 模拟**。误差 = 同一单位同一 loop 的位置差（格）。

| 场景 | 均值误差 | 90%误差 | 结束误差 | 关键指标（实测 / 模拟） |
|---|---|---|---|---|
| choke_AcropolisLE_headon_104_92_s11 | 0.20 | 0.70 | 0.11 | ling_A 横偏 1.07 / 0.59，通过 8/8（共8）；ling_B 横偏 0.71 / 0.60，通过 8/8（共8） |
| choke_AcropolisLE_headon_71_79_s11 | 0.29 | 0.89 | 0.03 | ling_A 横偏 0.88 / 0.59，通过 8/8（共8）；ling_B 横偏 1.30 / 0.60，通过 8/8（共8） |
| choke_AcropolisLE_hold_104_92_s11 | 0.71 | 2.12 | 0.26 | ling_A 横偏 1.67 / 1.53，通过 8/8（共8）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| choke_AcropolisLE_hold_71_79_s11 | 1.00 | 3.62 | 0.23 | ling_A 横偏 1.81 / 1.54，通过 8/8（共8）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| choke_AcropolisLE_idle_104_92_s11 | 0.14 | 0.69 | 0.15 | ling_A 横偏 0.05 / 0.08，通过 8/8（共8）；zealot_idle 最大位移 3.06 / 2.49，结束 0.33 / 0.23 |
| choke_AcropolisLE_idle_71_79_s11 | 0.10 | 0.17 | 0.08 | ling_A 横偏 0.07 / 0.13，通过 8/8（共8）；zealot_idle 最大位移 3.10 / 2.58，结束 0.00 / 0.28 |
| choke_EphemeronLE_headon_27_53_s11 | 0.25 | 0.85 | 0.05 | ling_A 横偏 1.07 / 0.60，通过 8/8（共8）；ling_B 横偏 0.65 / 0.59，通过 8/8（共8） |
| choke_EphemeronLE_headon_48_28_s11 | 0.44 | 1.80 | 0.25 | ling_A 横偏 0.86 / 0.60，通过 8/8（共8）；ling_B 横偏 1.11 / 0.59，通过 8/8（共8） |
| choke_EphemeronLE_hold_27_53_s11 | 0.53 | 1.74 | 0.09 | ling_A 横偏 1.75 / 1.41，通过 8/8（共8）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| choke_EphemeronLE_hold_48_28_s11 | 0.53 | 1.74 | 0.09 | ling_A 横偏 1.75 / 1.41，通过 8/8（共8）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| choke_EphemeronLE_idle_27_53_s11 | 0.10 | 0.30 | 0.10 | ling_A 横偏 0.05 / 0.06，通过 8/8（共8）；zealot_idle 最大位移 3.06 / 2.62，结束 0.11 / 0.27 |
| choke_EphemeronLE_idle_48_28_s11 | 0.09 | 0.18 | 0.08 | ling_A 横偏 0.06 / 0.13，通过 8/8（共8）；zealot_idle 最大位移 3.05 / 2.57，结束 0.00 / 0.28 |
| count_AcropolisLE_zergling_n16_156_111_75_90_s11 | 1.08 | 2.46 | 0.40 | zergling_trip 横偏 5.88 / 5.95 |
| count_AcropolisLE_zergling_n1_156_111_75_90_s11 | 0.13 | 0.31 | 0.00 | zergling_trip 横偏 4.97 / 5.24 |
| count_AcropolisLE_zergling_n24_156_111_75_90_s11 | 1.35 | 2.91 | 0.51 | zergling_trip 横偏 6.46 / 6.43 |
| count_AcropolisLE_zergling_n48_156_111_75_90_s11 | 3.41 | 7.53 | 2.29 | zergling_trip 横偏 7.66 / 7.54 |
| count_AcropolisLE_zergling_n4_156_111_75_90_s11 | 0.25 | 0.58 | 0.03 | zergling_trip 横偏 4.94 / 5.09 |
| count_AcropolisLE_zergling_n8_156_111_75_90_s11 | 0.42 | 1.30 | 0.10 | zergling_trip 横偏 5.35 / 5.43 |
| count_EphemeronLE_zergling_n16_112_79_45_38_s11 | 1.60 | 3.83 | 0.49 | zergling_trip 横偏 6.14 / 6.21 |
| count_EphemeronLE_zergling_n1_112_79_45_38_s11 | 1.19 | 3.09 | 0.00 | zergling_trip 横偏 6.07 / 6.06 |
| count_EphemeronLE_zergling_n24_112_79_45_38_s11 | 1.69 | 4.04 | 0.25 | zergling_trip 横偏 6.16 / 6.24 |
| count_EphemeronLE_zergling_n48_112_79_45_38_s11 | 2.73 | 5.24 | 2.54 | zergling_trip 横偏 6.43 / 6.52 |
| count_EphemeronLE_zergling_n4_112_79_45_38_s11 | 1.26 | 3.11 | 0.00 | zergling_trip 横偏 6.07 / 6.06 |
| count_EphemeronLE_zergling_n8_112_79_45_38_s11 | 1.39 | 3.69 | 0.21 | zergling_trip 横偏 6.06 / 6.07 |
| count_ThunderbirdLE_zergling_n16_89_123_117_58_s11 | 1.36 | 4.00 | 0.85 | zergling_trip 横偏 20.47 / 20.26 |
| count_ThunderbirdLE_zergling_n1_89_123_117_58_s11 | 0.04 | 0.08 | 0.00 | zergling_trip 横偏 20.27 / 20.25 |
| count_ThunderbirdLE_zergling_n24_89_123_117_58_s11 | 1.95 | 4.38 | 1.07 | zergling_trip 横偏 20.54 / 20.32 |
| count_ThunderbirdLE_zergling_n48_89_123_117_58_s11 | 3.25 | 6.95 | 2.63 | zergling_trip 横偏 20.74 / 20.52 |
| count_ThunderbirdLE_zergling_n4_89_123_117_58_s11 | 0.19 | 0.33 | 0.00 | zergling_trip 横偏 20.30 / 20.26 |
| count_ThunderbirdLE_zergling_n8_89_123_117_58_s11 | 1.34 | 3.08 | 1.58 | zergling_trip 横偏 20.35 / 20.26 |
| cross_same_s11 | 0.45 | 1.74 | 0.04 | ling_E 横偏 1.48 / 0.22；ling_N 横偏 2.03 / 0.40 |
| cross_speed_s11 | 0.36 | 1.29 | 0.01 | ling_E 横偏 1.42 / 0.36；marine_N 横偏 1.25 / 0.26 |
| duel_same_s11 | 0.01 | 0.04 | 0.00 | ling_E 横偏 0.22 / 0.19；ling_W 横偏 0.22 / 0.19 |
| duel_speed_s11 | 0.01 | 0.04 | 0.00 | ling_E 横偏 0.31 / 0.24；marine_W 横偏 0.15 / 0.14 |
| duelx_baneling_baneling_o0.3_s11 | 0.01 | 0.04 | 0.00 | baneling_E 横偏 0.21 / 0.19；baneling_W 横偏 0.22 / 0.19 |
| duelx_baneling_ghost_o0.3_s11 | 0.01 | 0.04 | 0.00 | baneling_E 横偏 0.18 / 0.16；ghost_W 横偏 0.25 / 0.21 |
| duelx_baneling_marine_o0.1_s11 | 0.03 | 0.10 | 0.00 | baneling_E 横偏 0.34 / 0.32；marine_W 横偏 0.35 / 0.26 |
| duelx_baneling_marine_o0.3_s11 | 0.02 | 0.07 | 0.00 | baneling_E 横偏 0.18 / 0.21；marine_W 横偏 0.29 / 0.17 |
| duelx_baneling_marine_o0.5_s11 | 0.00 | 0.02 | 0.00 | baneling_E 横偏 0.12 / 0.10；marine_W 横偏 0.09 / 0.08 |
| duelx_ghost_baneling_o0.1_s11 | 0.03 | 0.12 | 0.00 | ghost_E 横偏 0.42 / 0.32；baneling_W 横偏 0.34 / 0.25 |
| duelx_ghost_baneling_o0.3_s11 | 0.01 | 0.04 | 0.00 | ghost_E 横偏 0.26 / 0.21；baneling_W 横偏 0.17 / 0.16 |
| duelx_ghost_baneling_o0.5_s11 | 0.00 | 0.02 | 0.00 | ghost_E 横偏 0.09 / 0.09；baneling_W 横偏 0.12 / 0.07 |
| duelx_ghost_ghost_o0.3_s11 | 0.01 | 0.03 | 0.00 | ghost_E 横偏 0.21 / 0.18；ghost_W 横偏 0.20 / 0.18 |
| duelx_ghost_marine_o0.1_s11 | 0.03 | 0.14 | 0.00 | ghost_E 横偏 0.47 / 0.35；marine_W 横偏 0.30 / 0.22 |
| duelx_ghost_marine_o0.3_s11 | 0.01 | 0.05 | 0.00 | ghost_E 横偏 0.29 / 0.23；marine_W 横偏 0.15 / 0.14 |
| duelx_ghost_marine_o0.5_s11 | 0.00 | 0.02 | 0.00 | ghost_E 横偏 0.12 / 0.10；marine_W 横偏 0.07 / 0.07 |
| duelx_ghost_zergling_o0.3_s11 | 0.01 | 0.04 | 0.00 | ghost_E 横偏 0.21 / 0.18；zergling_W 横偏 0.22 / 0.20 |
| duelx_marine_marine_o0.3_s11 | 0.02 | 0.10 | 0.00 | marine_E 横偏 0.37 / 0.19；marine_W 横偏 0.17 / 0.19 |
| duelx_marine_reaper_o0.3_s11 | 0.01 | 0.02 | 0.00 | marine_E 横偏 0.11 / 0.10；reaper_W 横偏 0.34 / 0.28 |
| duelx_marine_zergling_o0.3_s11 | 0.01 | 0.05 | 0.00 | marine_E 横偏 0.15 / 0.14；zergling_W 横偏 0.30 / 0.24 |
| duelx_reaper_baneling_o0.1_s11 | 0.02 | 0.03 | 0.00 | reaper_E 横偏 0.52 / 0.40；baneling_W 横偏 0.16 / 0.18 |
| duelx_reaper_baneling_o0.3_s11 | 0.01 | 0.03 | 0.00 | reaper_E 横偏 0.35 / 0.27；baneling_W 横偏 0.08 / 0.12 |
| duelx_reaper_baneling_o0.5_s11 | 0.00 | 0.01 | 0.00 | reaper_E 横偏 0.15 / 0.13；baneling_W 横偏 0.06 / 0.06 |
| duelx_reaper_ghost_o0.1_s11 | 0.03 | 0.16 | 0.00 | reaper_E 横偏 0.54 / 0.37；ghost_W 横偏 0.35 / 0.21 |
| duelx_reaper_ghost_o0.3_s11 | 0.01 | 0.03 | 0.00 | reaper_E 横偏 0.29 / 0.25；ghost_W 横偏 0.15 / 0.14 |
| duelx_reaper_ghost_o0.5_s11 | 0.00 | 0.02 | 0.00 | reaper_E 横偏 0.13 / 0.12；ghost_W 横偏 0.08 / 0.07 |
| duelx_reaper_marine_o0.1_s11 | 0.01 | 0.03 | 0.00 | reaper_E 横偏 0.50 / 0.43；marine_W 横偏 0.17 / 0.16 |
| duelx_reaper_marine_o0.3_s11 | 0.01 | 0.02 | 0.00 | reaper_E 横偏 0.35 / 0.28；marine_W 横偏 0.10 / 0.10 |
| duelx_reaper_marine_o0.3_s11 | 0.01 | 0.02 | 0.00 | reaper_E 横偏 0.35 / 0.28；marine_W 横偏 0.10 / 0.10 |
| duelx_reaper_marine_o0.5_s11 | 0.00 | 0.01 | 0.00 | reaper_E 横偏 0.15 / 0.14；marine_W 横偏 0.05 / 0.05 |
| duelx_reaper_reaper_o0.3_s11 | 0.01 | 0.03 | 0.00 | reaper_E 横偏 0.26 / 0.19；reaper_W 横偏 0.19 / 0.19 |
| duelx_reaper_zergling_o0.1_s11 | 0.02 | 0.05 | 0.00 | reaper_E 横偏 0.47 / 0.36；zergling_W 横偏 0.24 / 0.22 |
| duelx_reaper_zergling_o0.3_s11 | 0.01 | 0.04 | 0.00 | reaper_E 横偏 0.28 / 0.24；zergling_W 横偏 0.17 / 0.15 |
| duelx_reaper_zergling_o0.5_s11 | 0.00 | 0.02 | 0.00 | reaper_E 横偏 0.13 / 0.11；zergling_W 横偏 0.09 / 0.07 |
| duelx_zergling_baneling_o0.1_s11 | 0.03 | 0.14 | 0.00 | zergling_E 横偏 0.46 / 0.34；baneling_W 横偏 0.34 / 0.24 |
| duelx_zergling_baneling_o0.3_s11 | 0.01 | 0.04 | 0.00 | zergling_E 横偏 0.27 / 0.22；baneling_W 横偏 0.17 / 0.16 |
| duelx_zergling_baneling_o0.5_s11 | 0.00 | 0.02 | 0.00 | zergling_E 横偏 0.13 / 0.10；baneling_W 横偏 0.07 / 0.07 |
| duelx_zergling_ghost_o0.1_s11 | 0.02 | 0.09 | 0.00 | zergling_E 横偏 0.39 / 0.30；ghost_W 横偏 0.28 / 0.27 |
| duelx_zergling_ghost_o0.3_s11 | 0.01 | 0.04 | 0.00 | zergling_E 横偏 0.23 / 0.20；ghost_W 横偏 0.20 / 0.18 |
| duelx_zergling_ghost_o0.5_s11 | 0.00 | 0.01 | 0.00 | zergling_E 横偏 0.09 / 0.09；ghost_W 横偏 0.11 / 0.08 |
| duelx_zergling_marine_o0.1_s11 | 0.03 | 0.13 | 0.00 | zergling_E 横偏 0.52 / 0.37；marine_W 横偏 0.31 / 0.21 |
| duelx_zergling_marine_o0.3_s11 | 0.01 | 0.05 | 0.00 | zergling_E 横偏 0.31 / 0.24；marine_W 横偏 0.14 / 0.14 |
| duelx_zergling_marine_o0.5_s11 | 0.00 | 0.02 | 0.00 | zergling_E 横偏 0.13 / 0.11；marine_W 横偏 0.07 / 0.07 |
| duelx_zergling_zergling_o0.3_s11 | 0.01 | 0.04 | 0.00 | zergling_E 横偏 0.22 / 0.19；zergling_W 横偏 0.22 / 0.19 |
| form_roach_2x2_sp4.4_s11 | 0.00 | 0.00 | 0.00 | roach_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_roach_2x2_sp4.6_s11 | 0.00 | 0.00 | 0.00 | roach_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_roach_2x2_sp4.8_s11 | 0.00 | 0.00 | 0.00 | roach_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_roach_2x2_sp4_s11 | 0.00 | 0.00 | 0.00 | roach_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_roach_2x2_sp5.2_s11 | 0.29 | 1.02 | 0.55 | roach_E 横偏 2.13 / 2.32；保形s 0.22 / 0.19 |
| form_roach_2x2_sp5.4_s11 | 0.28 | 1.02 | 0.52 | roach_E 横偏 2.23 / 2.41；保形s 0.21 / 0.18 |
| form_roach_2x2_sp5_s11 | 0.00 | 0.00 | 0.00 | roach_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_1x5_sp1.2_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_1x5_sp1.4_s11 | 0.34 | 0.77 | 0.53 | zergling_E 横偏 1.30 / 1.44；保形s 0.27 / 0.16 |
| form_zergling_1x5_sp1.6_s11 | 0.63 | 1.37 | 1.06 | zergling_E 横偏 1.95 / 1.68；保形s 0.15 / 0.14 |
| form_zergling_1x5_sp1.8_s11 | 0.51 | 1.06 | 0.85 | zergling_E 横偏 1.98 / 1.94；保形s 0.17 / 0.12 |
| form_zergling_2x2_sp1.5_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_2x2_sp1_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_2x2_sp2.5_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_2x2_sp2_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_2x2_sp3.5_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_2x2_sp3_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_2x2_sp4.2_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_2x2_sp4.4_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_2x2_sp4.6_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_2x2_sp4.8_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_2x2_sp4_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_2x2_sp5.1_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_2x2_sp5.2_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_2x2_sp5.3_s11 | 0.16 | 0.51 | 0.27 | zergling_E 横偏 2.37 / 2.47；保形s 0.15 / 0.14 |
| form_zergling_2x2_sp5.4_s11 | 0.20 | 0.58 | 0.33 | zergling_E 横偏 2.40 / 2.53；保形s 0.15 / 0.13 |
| form_zergling_2x2_sp5_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_4x3_sp1.2_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_4x3_sp1.4_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_4x3_sp1.6_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_4x3_sp1.8_s11 | 0.44 | 0.94 | 0.67 | zergling_E 横偏 0.85 / 1.02；保形s 0.37 / 0.39 |
| form_zergling_4x3_sp1_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_4x3_sp2.2_s11 | 0.55 | 1.15 | 0.79 | zergling_E 横偏 1.15 / 1.29；保形s 0.41 / 0.32 |
| form_zergling_4x3_sp2.4_s11 | 0.66 | 1.36 | 0.99 | zergling_E 横偏 1.37 / 1.39；保形s 0.42 / 0.30 |
| form_zergling_4x3_sp2_s11 | 0.66 | 1.62 | 1.02 | zergling_E 横偏 1.11 / 1.14；保形s 0.33 / 0.35 |
| form_zergling_5x1_sp1.2_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_5x1_sp1.4_s11 | 0.70 | 1.30 | 1.22 | zergling_E 横偏 0.00 / 0.00；保形s 0.51 / 0.54 |
| form_zergling_5x1_sp1.6_s11 | 0.50 | 0.88 | 0.83 | zergling_E 横偏 0.00 / 0.00；保形s 0.46 / 0.47 |
| form_zergling_5x1_sp1.8_s11 | 0.29 | 0.55 | 0.43 | zergling_E 横偏 0.00 / 0.00；保形s 0.40 / 0.42 |
| form_zergling_6x4_sp1.2_s11 | 0.44 | 0.92 | 0.72 | zergling_E 横偏 0.75 / 0.89；保形s 0.56 / 0.54 |
| form_zergling_6x4_sp1.4_s11 | 0.59 | 1.38 | 1.15 | zergling_E 横偏 0.93 / 1.07；保形s 0.45 / 0.40 |
| form_zergling_6x4_sp1.6_s11 | 0.46 | 0.96 | 0.72 | zergling_E 横偏 1.12 / 1.37；保形s 0.41 / 0.41 |
| form_zergling_6x4_sp1.8_s11 | 0.47 | 1.28 | 0.77 | zergling_E 横偏 1.30 / 1.55；保形s 0.36 / 0.37 |
| form_zergling_6x4_sp1_s11 | 0.00 | 0.00 | 0.00 | zergling_E 横偏 0.00 / 0.00；保形s 1.00 / 1.00 |
| form_zergling_6x4_sp2_s11 | 0.79 | 1.79 | 1.18 | zergling_E 横偏 1.73 / 1.87；保形s 0.30 / 0.30 |
| hold4_lings24_s11 | 1.65 | 3.66 | 1.93 | ling_E 横偏 2.59 / 3.22，通过 0/0（共24）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| hold4_thor_s11 | 0.26 | 1.30 | 0.03 | thor_E 横偏 1.39 / 0.00，通过 1/1（共1）；zealot_hold 最大位移 1.91 / 1.54，结束 0.03 / 0.00 |
| hold4_ultralisk_s11 | 0.73 | 2.34 | 0.53 | ultra_E 横偏 3.81 / 0.01，通过 1/1（共1）；zealot_hold 最大位移 4.53 / 2.25，结束 0.31 / 0.36 |
| hold_choke_marine_s11 | 1.00 | 2.32 | 1.28 | ling_E 横偏 1.76 / 1.70，通过 0/0（共8）；marine_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| hold_choke_zealot_s11 | 1.09 | 2.21 | 1.29 | ling_E 横偏 1.93 / 1.80，通过 0/0（共8）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| hold_push_s11 | 0.20 | 0.71 | 0.13 | ling_E 横偏 1.54 / 1.71；marine_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| idle4_ultralisk_s11 | 0.14 | 0.25 | 0.10 | ultra_E 横偏 0.01 / 0.01，通过 1/1（共1）；zealot_idle 最大位移 1.53 / 1.65，结束 0.07 / 0.17 |
| idle_choke_marine_s11 | 0.06 | 0.28 | 0.01 | ling_E 横偏 0.02 / 0.08，通过 8/8（共8）；marine_idle 最大位移 1.19 / 1.69，结束 0.00 / 0.00 |
| idle_choke_zealot_s11 | 0.09 | 0.41 | 0.00 | ling_E 横偏 0.02 / 0.07，通过 8/8（共8）；zealot_idle 最大位移 1.38 / 2.30，结束 0.00 / 0.00 |
| idle_push_s11 | 0.43 | 1.32 | 0.37 | ling_E 横偏 0.76 / 0.46；marine_idle 最大位移 3.23 / 2.29，结束 0.27 / 0.34 |
| overtake_s11 | 0.74 | 1.94 | 1.49 | marine_E 横偏 0.28 / 0.00；ling_E 横偏 0.55 / 0.00 |
| squeeze_adept_s11 | 0.08 | 0.16 | 0.03 | adept_E 横偏 1.87 / 1.59，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_archon_s11 | 0.30 | 1.49 | 0.52 | archon_E 横偏 2.06 / 2.46，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_cyclone_s11 | 0.32 | 1.67 | 0.36 | cyclone_E 横偏 1.93 / 2.48，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_disruptor_s11 | 0.19 | 0.81 | 0.19 | disruptor_E 横偏 1.84 / 2.03，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_hellion_s11 | 0.27 | 1.15 | 0.13 | hellion_E 横偏 1.81 / 2.50，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_helliontank_s11 | 0.19 | 0.81 | 0.19 | helliontank_E 横偏 1.84 / 2.03，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_hydralisk_s11 | 0.21 | 0.91 | 0.15 | hydralisk_E 横偏 1.97 / 2.03，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_immortal_s11 | 0.24 | 1.00 | 0.21 | immortal_E 横偏 1.94 / 2.33，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_infestor_s11 | 0.19 | 0.81 | 0.19 | infestor_E 横偏 1.84 / 2.03，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_lurkermp_s11 | 0.29 | 1.40 | 0.39 | lurkermp_E 横偏 2.08 / 2.21，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_marauder_s11 | 0.21 | 0.95 | 0.30 | marauder_E 横偏 1.92 / 1.58，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_queen_s11 | 0.25 | 1.08 | 0.25 | queen_E 横偏 2.05 / 2.07，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_ravager_s11 | 0.25 | 1.28 | 0.26 | ravager_E 横偏 1.93 / 2.27，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_roach_s11 | 0.07 | 0.12 | 0.02 | roach_E 横偏 1.75 / 1.60，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_sentry_s11 | 0.08 | 0.16 | 0.03 | sentry_E 横偏 1.87 / 1.59，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_siegetank_s11 | 0.58 | 1.76 | 0.37 | siegetank_E 横偏 1.57 / 0.00，通过 1/1（共1）；zealot_hold 最大位移 1.93 / 1.44，结束 0.33 / 0.24 |
| squeeze_siegetank_vs_thor_s11 | 0.47 | 2.05 | 1.11 | siegetank_E 横偏 1.89 / 2.38，通过 0/0（共1）；thor_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_stalker_s11 | 0.21 | 1.01 | 0.34 | stalker_E 横偏 1.83 / 2.29，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_thor_s11 | 0.26 | 1.30 | 0.03 | thor_E 横偏 1.39 / 0.00，通过 1/1（共1）；zealot_hold 最大位移 1.91 / 1.54，结束 0.03 / 0.00 |
| squeeze_thor_vs_ultralisk_s11 | 0.42 | 1.71 | 0.64 | thor_E 横偏 1.87 / 2.19，通过 0/0（共1）；ultralisk_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_ultralisk_s11 | 0.73 | 2.34 | 0.53 | ultralisk_E 横偏 3.81 / 0.01，通过 1/1（共1）；zealot_hold 最大位移 4.53 / 2.25，结束 0.31 / 0.36 |
| squeeze_ultralisk_vs_archon_s11 | 0.45 | 2.03 | 0.00 | ultralisk_E 横偏 1.99 / 0.01，通过 1/1（共1）；archon_hold 最大位移 2.58 / 2.38，结束 0.00 / 0.00 |
| squeeze_ultralisk_vs_thor_s11 | 0.68 | 2.76 | 0.72 | ultralisk_E 横偏 2.10 / 2.60，通过 0/0（共1）；thor_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_zealot_s11 | 0.17 | 1.08 | 0.28 | zealot_E 横偏 1.88 / 1.60，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_zergling_s11 | 0.23 | 0.94 | 0.53 | zergling_E 横偏 1.77 / 1.64，通过 0/0（共1）；zealot_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| squeeze_zergling_vs_archon_s11 | 0.40 | 1.31 | 0.42 | zergling_E 横偏 1.96 / 1.75，通过 0/0（共1）；archon_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| trip_AcropolisLE_hellion_156_111_75_90_s11 | 0.56 | 1.70 | 0.14 | hellion_trip 横偏 5.58 / 5.98 |
| trip_AcropolisLE_mixed_156_111_75_90_s11 | 0.79 | 1.71 | 0.41 | ling 横偏 5.33 / 5.45；roach 横偏 7.57 / 7.56；ultra 横偏 7.96 / 8.53 |
| trip_AcropolisLE_siegetank_156_111_75_90_s11 | 1.54 | 4.14 | 1.19 | siegetank_trip 横偏 6.67 / 6.98 |
| trip_AcropolisLE_stalker_156_111_75_90_s11 | 1.11 | 2.80 | 0.89 | stalker_trip 横偏 5.57 / 5.98 |
| trip_AcropolisLE_thor_156_111_75_90_s11 | 1.99 | 4.55 | 1.16 | thor_trip 横偏 7.05 / 7.36 |
| trip_AcropolisLE_ultralisk_156_111_75_90_s11 | 0.28 | 0.51 | 0.00 | ultralisk_trip 横偏 5.36 / 5.92 |
| trip_AcropolisLE_zealot_156_111_75_90_s11 | 0.51 | 0.83 | 0.55 | zealot_trip 横偏 5.62 / 5.82 |
| trip_AcropolisLE_zergling_51_29_64_142_s11 | 1.42 | 3.43 | 0.59 | zergling_trip 横偏 11.27 / 11.00 |
| trip_AcropolisLE_zergling_84_134_61_80_s11 | 1.68 | 4.95 | 0.19 | zergling_trip 横偏 5.29 / 2.85 |
| trip_DiscoBloodbathLE_hellion_112_116_59_54_s11 | 0.06 | 0.17 | 0.00 | hellion_trip 横偏 0.43 / 0.44 |
| trip_DiscoBloodbathLE_mixed_112_116_59_54_s11 | 0.44 | 1.21 | 1.03 | ling 横偏 1.10 / 0.66；roach 横偏 0.67 / 0.75；ultra 横偏 3.01 / 2.24 |
| trip_DiscoBloodbathLE_siegetank_112_116_59_54_s11 | 0.32 | 0.62 | 0.00 | siegetank_trip 横偏 0.87 / 0.85 |
| trip_DiscoBloodbathLE_stalker_112_116_59_54_s11 | 0.08 | 0.19 | 0.00 | stalker_trip 横偏 0.43 / 0.45 |
| trip_DiscoBloodbathLE_thor_112_116_59_54_s11 | 0.43 | 0.77 | 0.05 | thor_trip 横偏 1.01 / 0.88 |
| trip_DiscoBloodbathLE_ultralisk_112_116_59_54_s11 | 0.32 | 0.46 | 0.00 | ultralisk_trip 横偏 0.28 / 0.54 |
| trip_DiscoBloodbathLE_zealot_112_116_59_54_s11 | 0.06 | 0.16 | 0.00 | zealot_trip 横偏 0.25 / 0.28 |
| trip_DiscoBloodbathLE_zergling_160_29_46_52_s11 | 2.49 | 5.56 | 1.80 | zergling_trip 横偏 9.79 / 9.78 |
| trip_DiscoBloodbathLE_zergling_69_85_46_28_s11 | 0.47 | 0.91 | 0.41 | zergling_trip 横偏 1.28 / 1.19 |
| trip_EphemeronLE_hellion_112_79_45_38_s11 | 0.23 | 0.59 | 0.00 | hellion_trip 横偏 6.45 / 6.30 |
| trip_EphemeronLE_mixed_112_79_45_38_s11 | 1.69 | 3.31 | 2.18 | ling 横偏 6.12 / 6.07；roach 横偏 6.21 / 6.18；ultra 横偏 6.90 / 6.67 |
| trip_EphemeronLE_siegetank_112_79_45_38_s11 | 0.50 | 1.49 | 0.00 | siegetank_trip 横偏 6.91 / 6.55 |
| trip_EphemeronLE_stalker_112_79_45_38_s11 | 0.39 | 0.75 | 0.33 | stalker_trip 横偏 6.25 / 6.30 |
| trip_EphemeronLE_thor_112_79_45_38_s11 | 0.56 | 1.65 | 0.00 | thor_trip 横偏 6.97 / 6.67 |
| trip_EphemeronLE_ultralisk_112_79_45_38_s11 | 0.17 | 0.41 | 0.00 | ultralisk_trip 横偏 6.41 / 6.67 |
| trip_EphemeronLE_zealot_112_79_45_38_s11 | 1.37 | 3.64 | 0.00 | zealot_trip 横偏 6.05 / 6.19 |
| trip_EphemeronLE_zergling_33_67_63_15_s11 | 0.98 | 2.67 | 0.01 | zergling_trip 横偏 2.99 / 2.61 |
| trip_EphemeronLE_zergling_67_45_129_135_s11 | 0.98 | 2.29 | 0.71 | zergling_trip 横偏 21.12 / 21.32 |
| trip_ThunderbirdLE_hellion_89_123_117_58_s11 | 1.36 | 3.27 | 1.01 | hellion_trip 横偏 20.43 / 20.49 |
| trip_ThunderbirdLE_mixed_89_123_117_58_s11 | 2.34 | 5.12 | 2.00 | ling 横偏 20.30 / 20.26；roach 横偏 20.39 / 20.37；ultra 横偏 20.62 / 20.87 |
| trip_ThunderbirdLE_siegetank_89_123_117_58_s11 | 1.43 | 3.60 | 1.11 | siegetank_trip 横偏 20.74 / 20.74 |
| trip_ThunderbirdLE_stalker_89_123_117_58_s11 | 1.01 | 2.46 | 0.37 | stalker_trip 横偏 20.40 / 20.49 |
| trip_ThunderbirdLE_thor_89_123_117_58_s11 | 2.59 | 5.03 | 0.00 | thor_trip 横偏 20.87 / 20.87 |
| trip_ThunderbirdLE_ultralisk_56_43_107_122_s11 | 0.17 | 0.30 | 0.00 | ultralisk_trip 横偏 16.75 / 16.98 |
| trip_ThunderbirdLE_zealot_89_123_117_58_s11 | 0.49 | 1.60 | 0.54 | zealot_trip 横偏 20.28 / 20.37 |
| trip_ThunderbirdLE_zergling_133_138_68_62_s11 | 1.64 | 4.27 | 0.54 | zergling_trip 横偏 18.22 / 17.67 |
| trip_ThunderbirdLE_zergling_29_53_90_99_s11 | 0.81 | 1.79 | 0.04 | zergling_trip 横偏 0.73 / 1.12 |
| trip_ThunderbirdLE_zergling_56_43_107_122_s11 | 0.74 | 1.44 | 0.30 | zergling_trip 横偏 16.72 / 16.46 |
| trip_TritonLE_hellion_130_47_69_102_s11 | 0.02 | 0.07 | 0.00 | hellion_trip 横偏 0.09 / 0.11 |
| trip_TritonLE_mixed_130_47_69_102_s11 | 0.83 | 1.82 | 1.29 | ling 横偏 1.00 / 0.67；roach 横偏 1.02 / 1.20；ultra 横偏 1.61 / 2.23 |
| trip_TritonLE_siegetank_130_47_69_102_s11 | 0.25 | 0.43 | 0.00 | siegetank_trip 横偏 0.49 / 0.32 |
| trip_TritonLE_stalker_130_47_69_102_s11 | 0.03 | 0.07 | 0.00 | stalker_trip 横偏 0.08 / 0.11 |
| trip_TritonLE_thor_130_47_69_102_s11 | 0.25 | 0.45 | 0.00 | thor_trip 横偏 0.65 / 0.45 |
| trip_TritonLE_ultralisk_130_47_69_102_s11 | 0.16 | 0.23 | 0.00 | ultralisk_trip 横偏 0.01 / 0.00 |
| trip_TritonLE_zealot_130_47_69_102_s11 | 0.06 | 0.13 | 0.00 | zealot_trip 横偏 0.00 / 0.01 |
| trip_TritonLE_zergling_106_139_156_106_s11 | 0.12 | 0.27 | 0.00 | zergling_trip 横偏 5.87 / 5.76 |
| trip_TritonLE_zergling_163_162_95_76_s11 | 3.55 | 7.74 | 0.72 | zergling_trip 横偏 10.82 / 10.78 |
| trip_WintersGateLE_hellion_107_40_46_85_s11 | 0.55 | 1.47 | 0.24 | hellion_trip 横偏 8.42 / 8.36 |
| trip_WintersGateLE_mixed_107_40_46_85_s11 | 1.46 | 3.03 | 1.87 | ling 横偏 8.50 / 8.43；roach 横偏 9.46 / 9.34；ultra 横偏 12.25 / 12.51 |
| trip_WintersGateLE_siegetank_107_40_46_85_s11 | 0.79 | 1.42 | 0.41 | siegetank_trip 横偏 8.67 / 8.48 |
| trip_WintersGateLE_stalker_107_40_46_85_s11 | 0.25 | 0.35 | 0.24 | stalker_trip 横偏 8.22 / 8.36 |
| trip_WintersGateLE_thor_107_40_46_85_s11 | 0.97 | 1.81 | 0.51 | thor_trip 横偏 8.95 / 8.66 |
| trip_WintersGateLE_ultralisk_107_40_46_85_s11 | 0.39 | 0.60 | 0.00 | ultralisk_trip 横偏 8.78 / 9.04 |
| trip_WintersGateLE_zealot_107_40_46_85_s11 | 0.44 | 0.98 | 0.05 | zealot_trip 横偏 8.38 / 8.36 |
| trip_WintersGateLE_zergling_117_61_151_102_s11 | 3.11 | 5.37 | 0.84 | zergling_trip 横偏 10.06 / 10.33 |
| trip_WintersGateLE_zergling_140_133_39_74_s11 | 1.13 | 2.70 | 0.43 | zergling_trip 横偏 7.36 / 7.25 |
| trip_WorldofSleepersLE_hellion_44_101_119_129_s11 | 0.32 | 0.73 | 0.00 | hellion_trip 横偏 15.07 / 14.99 |
| trip_WorldofSleepersLE_mixed_44_101_119_129_s11 | 0.97 | 1.83 | 1.33 | ling 横偏 14.87 / 14.79；roach 横偏 14.93 / 14.97；ultra 横偏 13.77 / 13.82 |
| trip_WorldofSleepersLE_siegetank_44_101_119_129_s11 | 1.06 | 2.45 | 0.87 | siegetank_trip 横偏 15.21 / 15.23 |
| trip_WorldofSleepersLE_stalker_44_101_119_129_s11 | 0.23 | 0.58 | 0.00 | stalker_trip 横偏 14.86 / 14.99 |
| trip_WorldofSleepersLE_thor_44_101_119_129_s11 | 1.22 | 2.82 | 1.01 | thor_trip 横偏 15.33 / 15.35 |
| trip_WorldofSleepersLE_ultralisk_44_101_119_129_s11 | 0.34 | 0.56 | 0.00 | ultralisk_trip 横偏 15.08 / 15.36 |
| trip_WorldofSleepersLE_zealot_44_101_119_129_s11 | 0.52 | 1.21 | 0.52 | zealot_trip 横偏 14.74 / 14.87 |
| trip_WorldofSleepersLE_zergling_126_49_111_105_s11 | 0.53 | 1.16 | 0.38 | zergling_trip 横偏 7.28 / 7.10 |
| trip_WorldofSleepersLE_zergling_82_111_156_38_s11 | 4.93 | 14.15 | 1.36 | zergling_trip 横偏 22.66 / 13.79 |
| aduel_ling_ling_s11 | 0.06 | 0.37 | 0.00 | zergling_E 横偏 0.22 / 0.19；zergling_W 横偏 0.21 / 0.19 |
| aduel_ling_marine_s11 | 0.06 | 0.30 | 0.00 | zergling_E 横偏 0.31 / 0.24；marine_W 横偏 0.14 / 0.14 |
| aduel_reaper_marine_s11 | 0.05 | 0.29 | 0.00 | reaper_E 横偏 0.35 / 0.28；marine_W 横偏 0.10 / 0.10 |
| aflee_d4_s11 | 0.00 | 0.00 | 0.00 | ht_idle 最大位移 0.00 / 0.00，结束 0.00 / 0.00；mine_idle 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| ahold4_ultra_mine_s11 | 0.39 | 0.92 | 0.24 | ultra_E 横偏 2.15 / 0.00，通过 1/1（共1）；mine_hold 最大位移 4.40 / 1.51，结束 0.29 / 0.00 |
| ahold_choke_mine_s11 | 0.95 | 2.11 | 1.52 | ht_E 横偏 1.97 / 1.68，通过 0/0（共8）；mine_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| aidle_choke_mine_s11 | 0.08 | 0.30 | 0.00 | ht_E 横偏 0.03 / 0.05，通过 8/8（共8）；mine_idle 最大位移 1.86 / 2.62，结束 0.00 / 0.00 |
| eblock_1ht_s11 | 0.10 | 0.35 | 0.00 | ht_E 横偏 0.82 / 0.90，通过 1/1（共1）；mine_idle 最大位移 4.30 / 4.30，结束 0.70 / 0.70 |
| eblock_3ht_s11 | 0.18 | 0.74 | 0.19 | ht_E 横偏 0.32 / 0.39，通过 3/3（共3）；mine_idle 最大位移 4.12 / 4.12，结束 2.02 / 1.35 |
| eblock_diag_s11 | 0.93 | 2.64 | 0.00 | ht_E 横偏 0.22 / 0.55，通过 1/1（共1）；mine_idle 最大位移 4.12 / 4.12，结束 1.94 / 1.36 |
| eduel_ling_ling_s11 | 0.06 | 0.37 | 0.00 | zergling_E 横偏 0.22 / 0.19；zergling_W 横偏 0.21 / 0.19 |
| eduel_ling_marine_s11 | 0.06 | 0.30 | 0.00 | zergling_E 横偏 0.31 / 0.24；marine_W 横偏 0.14 / 0.14 |
| eduel_reaper_marine_s11 | 0.05 | 0.29 | 0.00 | reaper_E 横偏 0.34 / 0.28；marine_W 横偏 0.10 / 0.10 |
| eflee_d4_s11 | 0.00 | 0.00 | 0.00 | ht_idle 最大位移 0.00 / 0.00，结束 0.00 / 0.00；mine_idle 最大位移 3.95 / 3.95，结束 3.95 / 3.95 |
| eflee_d6_s11 | 0.01 | 0.00 | 0.00 | ht_idle 最大位移 0.13 / 0.00，结束 0.00 / 0.00；mine_idle 最大位移 4.30 / 4.30，结束 4.30 / 4.30 |
| eflee_d7_s11 | 0.00 | 0.00 | 0.00 | ht_idle 最大位移 0.00 / 0.00，结束 0.00 / 0.00；mine_idle 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| eflee_d8_s11 | 0.00 | 0.00 | 0.00 | ht_idle 最大位移 0.00 / 0.00，结束 0.00 / 0.00；mine_idle 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| eflee_pass_s11 | 0.04 | 0.25 | 0.00 | ht_E 横偏 0.00 / 0.00；mine_idle 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| ehold4_ultra_mine_s11 | 0.37 | 1.54 | 0.23 | ultra_E 横偏 1.86 / 2.26，通过 0/0（共1）；mine_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| ehold_choke_mine_s11 | 0.92 | 1.86 | 1.38 | ht_E 横偏 1.59 / 1.68，通过 0/0（共8）；mine_hold 最大位移 0.00 / 0.00，结束 0.00 / 0.00 |
| eidle_choke_mine_s11 | 4.46 | 11.84 | 8.63 | ht_E 横偏 1.61 / 1.51，通过 6/7（共8）；mine_idle 最大位移 17.73 / 15.93，结束 16.63 / 12.96 |
| eopen_1ht_s11 | 0.06 | 0.29 | 0.00 | ht_E 横偏 0.69 / 0.71；mine_idle 最大位移 4.12 / 4.12，结束 0.91 / 0.91 |

## 按场景类别的平均位置误差

| 类别 | 场景数 | 平均误差（格） |
|---|---|---|
| aflee | 1 | 0.00 |
| duel | 2 | 0.01 |
| eflee | 5 | 0.01 |
| duelx | 40 | 0.01 |
| aduel | 3 | 0.06 |
| eduel | 3 | 0.06 |
| eopen | 1 | 0.06 |
| idle_choke | 2 | 0.07 |
| aidle | 1 | 0.08 |
| choke:idle | 4 | 0.11 |
| idle4 | 1 | 0.14 |
| hold_push | 1 | 0.20 |
| form | 45 | 0.20 |
| trip:ultralisk | 7 | 0.26 |
| choke:headon | 4 | 0.30 |
| squeeze | 26 | 0.30 |
| eblock | 3 | 0.40 |
| cross | 2 | 0.41 |
| idle_push | 1 | 0.43 |
| trip:stalker | 7 | 0.44 |
| trip:hellion | 7 | 0.44 |
| count:n1 | 3 | 0.45 |
| trip:zealot | 7 | 0.49 |
| count:n4 | 3 | 0.57 |
| ehold | 2 | 0.64 |
| ahold | 2 | 0.67 |
| choke:hold | 4 | 0.69 |
| overtake | 1 | 0.74 |
| trip:siegetank | 7 | 0.84 |
| hold4 | 3 | 0.88 |
| hold_choke | 2 | 1.04 |
| count:n8 | 3 | 1.05 |
| trip:thor | 7 | 1.14 |
| trip:mixed | 7 | 1.22 |
| count:n16 | 3 | 1.35 |
| trip:zergling | 15 | 1.64 |
| count:n24 | 3 | 1.66 |
| count:n48 | 3 | 3.13 |
| eidle | 1 | 4.46 |
