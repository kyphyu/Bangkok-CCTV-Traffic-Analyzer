# Findings (checked against the real master tables)

Data: 100 cameras, 25-31 Aug 2026, hours 06:00-20:59. 10,728 camera-hour rows (of 11,200 possible, 96%); 10,102 pass the analysis checks (59,715 valid pictures, after also removing frozen and colour-bar test-card pictures; see notebook 13). The cameras sit at 80 distinct sites (some are opposite directions of the same spot).

## Solid
- **Rush hours are sharp.** The busiest typical weekday hour is a median 1.43x the camera's own average hour (middle half 1.32-1.59x, highest 2.17x). 36 cameras peak at 17:00 and 31 at 07:00-08:00.
- **Weekends are lighter, and weather does not explain it.** Median weekend traffic is 78% of weekday (middle half 71-85%; range 44%-97%). Saturday was 82% and Sunday 76% of weekday traffic. Sunday was almost dry yet lower than the wetter Saturday. Ordinary day-to-day variation among weekdays is within +/-4%, so the 18-23% weekend drop is far larger.
- **Which roads drop most on weekends is repeatable.** Saturday and Sunday rankings of cameras agree (Spearman 0.64).
- **Motorcycles are a larger share of traffic at rush hour:** 28.6% vs 24.4% at midday (+2.9 points; higher at rush in 76% of cameras; p < 0.001). The detector misses some motorcycles, so read as "at least".

## Modest
- **Cameras with more lanes lose more traffic on weekends** (Spearman -0.38, p = 0.002, 60 sites with lane data). Exploratory: about 24 road-feature comparisons were run, so one or two results at p < 0.05 can appear by chance. This one only just survives a strict correction.
- **Motorcycle share is higher nearer the city centre** (rho -0.30 with distance, p = 0.006) and lower on bridges (rho -0.30, p = 0.008). Exploratory, same caution.
- **Rain lowers the motorcycle share slightly:** -1.4 points (95% interval -3.4 to -0.01). Borderline.

## Unclear (and we say so)
- **Rain and traffic volume:** -1.5% overall (95% interval -8.6 to +3.7); weekdays only -3.9% (-9.3 to +0.9). Only 20% of hours had 1 mm+ of rain, mostly 11:00-15:59 and mostly on Fri 28 and Sat 29, so rain is mixed with day of week. 7 days only.
- **Road types:** cameras form a spectrum, not clean groups (silhouette 0.23), so we use plain rush/weekend labels.
- **Peak strength is not explained by any road feature we have** (lanes, speed limit, station distance, bridge, one-way, motorway).
- **Individual camera labels are noisy near the boundaries.** Splitting the weekdays in two (3 days vs 2 days), a camera's peak strength agrees at Spearman 0.68 and its peak hour agrees within one hour for 64% of cameras. With all five weekdays the agreement should be higher (about 0.8), but a single camera's label is still a rough guide.

## Detector accuracy (100 test pictures, 20 held-out cameras)
- Finds 78% of real vehicles; about 85% of detections are correct; counts run about 9% low.
- Day recall 81%, night 74%, twilight 74%; dry 79%, rainy 77%. None of these differences is clearly beyond chance (small groups).
- The rainy count error is -11.7% (95% interval -17.0 to -6.4), the dry -5.7% (-12.1 to +0.4).
- Hours 19-20 are dark. Night recall is only about 7 points lower than day, while city traffic at 19-20h is 40-50% below normal, so most of that drop is likely real, but evening readings are less certain.

## Data quality notes
- Thursday 27 Aug 06:00-08:50 is mostly missing from the source.
- 16 camera-hours were removed as stuck/empty feeds (e.g. camera 395 on 28 Aug).
- Locations: 71 verified against the city's camera layer, 12 flagged "check", 17 not in that layer; 1 clear mismatch (camera 158, 935 m).
- English camera names in the source were wrong or junk for 16 cameras; fixed by hand from the Thai names (`data/camera_names.csv`).
- Road features come from the nearest OpenStreetMap road and are noisy: 23 of 100 cameras have no lane count, 21 no speed limit, and some footbridges and expressway-side cameras are matched to a different road (e.g. camera 150, a Rama 6 Road footbridge, matched to an expressway). Treat road-feature results as rough.
