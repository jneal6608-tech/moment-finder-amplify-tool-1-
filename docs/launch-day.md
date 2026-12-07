# Launch day checklist

Everything in the code is built and tested before this day. Launch needs an Apify account, which must belong to an
adult: Apify requires account holders to be at least 18, and payouts need identity verification with a legal ID.

## Before the session (the account holder, about 15 minutes)

1. Create a free account at apify.com, in the account holder's own name.
2. Under **Settings > API & Integrations**, find the API token. Keep it private: it's entered into Claude's secure
   form (or the environment settings), never pasted into a chat.
3. Later, before the first payout: complete **billing details**, a **payment method**, and **identity verification**
   (a clear photo of a legal ID, name matching the billing details).

## The launch session (Claude does these; about an hour)

1. ★ Test caption fetching on Apify's servers: 10 videos with no proxy, datacenter proxy and residential proxy.
   Report the success rate and cost per video, and set the proxy default.
2. Push the Actor as **private** (`apify push`) and add `ANTHROPIC_API_KEY` as a **secret** environment variable.
3. Run the 30 evaluation videos on the platform. Report hit rate and cost per video (target: average ≤ $0.02).
4. ★ Set up monetization in Apify Console: pay-per-event, one event `video-analyzed` at $0.20, enable the
   `apify-actor-start` synthetic event, minimum run limit $0.20.
5. ★ With explicit approval only: make the Actor public on the Apify Store.

## Costs to expect

- Apify account: free. Proxy and compute are deducted from earnings; the free monthly credit covers testing.
- Claude (Anthropic): about $0.001–0.005 per video; the 30-video test run costs well under $0.50.
