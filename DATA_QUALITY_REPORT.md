# Twiggy Genie — Dataset Quality & Preprocessing Report

## 1. Record Counts (Before & After Preprocessing)
| Dataset | Before | After | Quarantined |
|---|---:|---:|---:|
| Restaurants | 120 | 120 | 0 |
| Dishes | 3000 | 3000 | 0 |
| Evaluation Intents | 40 | 40 | 0 |

## 2. Missing, Null & Empty Values
- **Restaurants (`restaurants.json`)**: nulls={}, empty={}, whitespace-only={}, edge-whitespace={}
- **Dishes (`dishes.json`)**: nulls={}, empty={}, empty allergen lists (`[]`)=875 / 3000 (handled conservatively: incomplete allergen metadata is never treated as verified allergen-free)

## 3. Duplicate Detection & Resolution
- Duplicate Restaurant IDs: 0
- Duplicate Dish IDs: 0 (removed: 0)
- Same-restaurant duplicate dish names: 882
- Legitimate cross-restaurant shared dish names retained: 2770
- Legitimate dish variants (`Combo`/`Large`/`Regular`/`Special`) retained: 2304

## 4. Cross-File Consistency (JSON vs CSV) & Foreign Keys
- Restaurants: JSON=120, CSV=120, mismatches=0
- Dishes: JSON=3000, CSV=3000, mismatches=0
- Orphan dish foreign keys (`restaurant_id` missing): 0

## 5. Cuisine, Diet & Allergen Taxonomy
- **Cuisines present in dataset**: Biryani, Chinese, Desserts, Healthy, North Indian, Seafood, South Indian, Street Food
- **Unexpected cuisines**: []
- **Diet labels (`veg_type`)**: {'egg': 193, 'nonveg': 775, 'veg': 2032}
- **Allergens**: {'dairy': 860, 'egg': 255, 'gluten': 732, 'peanut': 372, 'shellfish': 191, 'soy': 375, 'tree_nut': 348}
- **Closed restaurants preserved**: 9
