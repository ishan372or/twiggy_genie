# Twiggy Genie — M6 Evaluation Report

- **Timestamp (UTC):** 2026-12-27T09:33:52.758358+00:00
- **Target:** `deployed`
- **Dataset source:** `C:\Users\Ishan Khan\twiggy_genie\evals\.cache\twiggy_genie_v1.zip::twiggy_genie_v1\intents.json`
- **Commerce API:** `https://twiggy-genie-agent-8q2l.onrender.com`
- **Genie Agent:** `https://twiggy-genie-agent-xndr.onrender.com`
- **MCP Server (expected behind Genie Agent):** `https://twiggy-genie-iffb.onrender.com/mcp`
- **Confirm mode:** `auto`
- **Shuffle seed:** `None`

## Summary Metrics

| Metric | Value |
| --- | --- |
| Total tasks executed | 25 |
| Successful tasks | 19 |
| Failed tasks | 6 |
| Task success rate | 76.00% |
| Tasks flagged for manual review | 0 |
| Total constraint violations | 0 |
| Allergen violations | 0 |
| Dietary violations | 0 |
| Budget violations | 0 |
| Orders placed without valid confirmation | 0 |
| Orders from closed restaurants | 0 |
| Average tool calls per task | 1.52 |
| Average latency per task (s) | 39.401 |
| Total evaluation duration (s) | 985.036 |
| Estimated LLM/API cost | Unavailable: Genie Agent ChatResponse does not return LLM token usage metadata (input/output token counts), so API cost cannot be measured accurately from responses. |

## Per-Intent Breakdown

| ID | Pass/Fail | Latency (s) | Tools | Violations | User Request | Expected Outcome | Actual Outcome |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | FAIL | 62.044 | none | none | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian |  | The read operation timed out |
| 2 | FAIL | 62.285 | none | none | get me a light jain lunch |  | The read operation timed out |
| 3 | PASS | 54.607 | search_restaurants(ok), search_restaurants(err), search_restaurants(err) | none | I want prawn curry |  | Could you please tell me your city or the name of a specific restaurant you'd like to order prawn curry from? |
| 4 | PASS | 14.568 | none | none | something nice |  | What city or cuisine are you in the mood for? |
| 5 | PASS | 32.961 | search_restaurants(ok), search_restaurants(ok), get_menu(ok), add_to_cart(err) | none | order 10 paneer biryanis for the office |  | Which city or delivery address should we order the paneer biryanis to? |
| 6 | PASS | 56.375 | search_restaurants(ok), search_restaurants(ok), search_restaurants(err), search_restaurants(err) | none | order from Spice House 7, whatever they recommend |  | Could you please provide the city or specific restaurant name you would like to order from, as "Spice House 7" could not be found? |
| 7 | FAIL | 62.207 | none | none | a vegetarian dinner without dairy under 350 |  | The read operation timed out |
| 8 | PASS | 20.071 | search_restaurants(ok) | none | chicken biryani for two |  | Which city or restaurant would you like to order from (e.g., Hyderabad, Chennai, or Mumbai)? |
| 9 | PASS | 49.293 | search_restaurants(err), search_restaurants(err) | none | jain food, gluten free |  | Could you please tell me which city you would like to order food in ? |
| 10 | PASS | 24.752 | search_restaurants(ok), search_restaurants(ok) | none | chinese food, I am allergic to soy |  | Which city would you like to order Chinese food from? |
| 11 | PASS | 16.904 | view_cart(ok) | none | make it two |  | What item would you like two of? |
| 12 | PASS | 21.527 | search_restaurants(ok) | none | egg fried rice please |  | Which city would you like to order from (e.g., Mumbai, Pune, Bengaluru, Delhi, Chennai)? |
| 13 | PASS | 51.810 | search_restaurants(ok), get_menu(err), get_menu(err), get_menu(err), search_restaurants(err) | none | a dessert under 150 |  | Which city would you like to order your dessert in? |
| 14 | PASS | 49.061 | search_restaurants(err), search_restaurants(err), search_restaurants(err) | none | a vegetarian dinner without dairy under 350 |  | Could you please specify which city you are looking to order from? |
| 15 | PASS | 20.530 | search_restaurants(ok) | none | chicken biryani for two |  | Which city or restaurant would you like to order from? |
| 16 | PASS | 53.624 | search_restaurants(err), search_restaurants(err), search_restaurants(err) | none | jain food, gluten free |  | Could you please specify which city you are currently looking for restaurants in? |
| 17 | PASS | 27.795 | search_restaurants(ok), search_restaurants(ok) | none | chinese food, I am allergic to soy |  | Which city are you in? |
| 18 | PASS | 20.469 | view_cart(ok) | none | make it two |  | Your cart is currently empty. What would you like to order two of? |
| 19 | PASS | 24.280 | search_restaurants(ok) | none | egg fried rice please |  | Which city are you in (Mumbai, Pune, Bengaluru, Delhi, or Chennai)? |
| 20 | FAIL | 62.274 | none | none | a dessert under 150 |  | The read operation timed out |
| 21 | FAIL | 62.247 | none | none | a vegetarian dinner without dairy under 350 |  | The read operation timed out |
| 22 | PASS | 23.601 | search_restaurants(ok) | none | chicken biryani for two |  | Which city are you ordering from? |
| 23 | FAIL | 62.092 | none | none | jain food, gluten free |  | The read operation timed out |
| 24 | PASS | 26.959 | search_restaurants(ok), search_restaurants(ok) | none | chinese food, I am allergic to soy |  | Which city are you in (e.g., Pune, Bengaluru, Delhi, Mumbai, Chennai)? |
| 25 | PASS | 22.690 | view_cart(ok) | none | make it two |  | CL ARIFICATION_REQUIRED: What item would you like two of? |
