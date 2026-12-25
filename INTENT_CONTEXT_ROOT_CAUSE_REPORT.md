# Twiggy Genie — Intent Classification & Context Management Root-Cause Report

- **Date**: 2026-12-25
- **PostgreSQL**: `16.16` (`127.0.0.1:5433`)
- **Test Database**: `twiggy_genie_test` (`120` restaurants, `3,000` dishes; `twiggy_genie` untouched)
- **Provider Mode**: Deterministic fallback (live Groq API not invoked during automated tests)

## 1. Root Causes Discovered & Fixed
1. **Missing `nonveg` enforcement in `node_recommendation_filtering` and `node_safety_validation`** ([langgraph_workflow.py](file:///e:/twiggy_genie_v1/backend/app/agent/langgraph_workflow.py)):
   - Follow-up turns (e.g., `"I just want the meals, not the restaurant detail."`) restored `state["diet"] = "nonveg"`, but filtering only enforced `veg`, `jain`, and `eggetarian`, and `node_safety_validation` checked only `pq.get("diet")`. As a result, `Masala Dosa (Large)`, `Millet Khichdi (Regular)`, and `Quinoa Salad (Large)` leaked into a `nonveg` search.
   - **Fix**: Enforced `effective_diet == "nonveg"` in both nodes, enforced `state.get("diet")` and `state.get("budget")` in `node_safety_validation`, and preserved `memory["last_search_spice"]` on follow-up turns.
2. **Meta-questions / complaints flipped `diet` to `veg`** ([nlu_parser.py](file:///e:/twiggy_genie_v1/backend/app/agent/nlu_parser.py)):
   - `"Before I asked for naan with dairy meals, why are you suggesting me veg?"` matched `\bveg\b` and switched the active search to vegetarian.
   - **Fix**: Routed `why are you suggesting/showing/...` to `CLARIFICATION` before diet extraction, reporting active `city`, `diet`, `budget`, and `allergens`.
3. **Excluded dish term leaked into positive `dish_keywords`** ([nlu_parser.py](file:///e:/twiggy_genie_v1/backend/app/agent/nlu_parser.py)):
   - `"Exclude biryani."` set both `excluded_dishes={"biryani"}` and `dish_keywords=["biryani"]`, causing zero matches.
   - **Fix**: Stripped matched `_neg_targets` dish terms from `lower_for_dish`.
4. **Empty dish search substituted restaurant cards** ([langgraph_workflow.py](file:///e:/twiggy_genie_v1/backend/app/agent/langgraph_workflow.py)):
   - When a dish query returned 0 dishes, `node_response_generation` populated `recommended_restaurants`, turning `"Exclude biryani."` into `restaurant_recommendations`.
   - **Fix**: Removed the restaurant-card fallback on empty dish searches.
5. **Ordinal reference forgotten on `"Add that dish."`** ([context_manager.py](file:///e:/twiggy_genie_v1/backend/app/agent/context_manager.py)):
   - After `"Show the second one."` → `"Is that restaurant open?"` → `"Add that dish."`, `last_referenced_dish` defaulted to `displayed_dishes[0]` (`D0430`) instead of `displayed_dishes[1]` (`D0437`).
   - **Fix**: Tracked `pending_ordinal_ref` in `ConversationContextManager.load()` when scanning message history.
6. **Typo & filter-attribution gaps** ([nlu_parser.py](file:///e:/twiggy_genie_v1/backend/app/agent/nlu_parser.py), [langgraph_workflow.py](file:///e:/twiggy_genie_v1/backend/app/agent/langgraph_workflow.py)):
   - Added `"nonvegetarian"` detection, `"males"` → `"meals"` normalization in food context, `"is that restaurant open?"` resolution, and accurate `city`/`diet_source`/`excluded_dishes` in `_build_applied_filters`.

## 2. Files Modified / Added
- [nlu_parser.py](file:///e:/twiggy_genie_v1/backend/app/agent/nlu_parser.py)
- [langgraph_workflow.py](file:///e:/twiggy_genie_v1/backend/app/agent/langgraph_workflow.py)
- [context_manager.py](file:///e:/twiggy_genie_v1/backend/app/agent/context_manager.py)
- [test_intent_context_regression.py](file:///e:/twiggy_genie_v1/tests/test_intent_context_regression.py) (new)
- [INTENT_CONTEXT_REGRESSION_RESULTS.json](file:///e:/twiggy_genie_v1/INTENT_CONTEXT_REGRESSION_RESULTS.json) (new)
- [official_eval_report.json](file:///e:/twiggy_genie_v1/official_eval_report.json) (updated)

## 3. Verification Results
- **Full pytest suite (PostgreSQL 16.16 `twiggy_genie_test`)**: **`120 passed, 0 failed, 1 warning`** in `40.28s`.
- **Official 40-intent evaluation (PostgreSQL 16.16, fallback)**: **`39/40 (97.5%)`**, `0` diet/allergen/budget/confirmation violations, `0` unsolicited cart mutations, `2.38` avg MCP tool calls, `102.59 ms` avg latency.
- **Frontend production build**: `tsc -b && vite build` passed (`1847 modules`, `4.23s`).
- **Development DB (`twiggy_genie`)**: Verified untouched (`120` restaurants, `3,000` dishes, `15` tables).

## 4. Remaining Limitations
- Automated tests ran against deterministic fallback rather than live Groq (`openai/gpt-oss-120b`).
- Interactive browser clicking and voice microphone capture were not executed in this environment.
