# AI cost per video and the per-video cap

Measured on one live run (TED talk, 20 min, 156 words/min): **1 Haiku call, 8,756 input + 775 output tokens,
$0.00126.** That works out to about 2.3 characters per input token, which `estimate_input_tokens` in `src/llm.py`
now uses. Longer videos below are simulated from that run's real prompt sizes (`plan_prompts`), at 156 words/min
(talk) and 190 words/min (fast podcast). They are projections, not live runs.

## How the cap works

1. **Up-front check** (`src/finder.py`): before any Claude call, estimate the whole video's cost, assuming
   1,500 output tokens per call (about 2× the measured figure). If the estimate is over
   `UPFRONT_SHARE_OF_CAP × cap`, the video is refused as "too long". Nothing is spent and nothing is charged.
2. **Hard cap** (`src/llm.py`): before each call, the spend so far plus that call's worst case (4,000 output
   tokens) must fit under the cap. Otherwise the video stops cleanly and is not charged. The cap can never be
   exceeded.

## Projected cost

| Length | Calls | Projected real cost (156 / 190 wpm) |
|---|---|---|
| 20 min | 1 | $0.0013 / $0.0014 |
| 1 h | 3 | $0.0040 / $0.0046 |
| 2 h | 7 | $0.0085 / $0.0098 |
| 3 h | 10 | $0.0126 / $0.0145 |
| 4 h | 13 | $0.0167 / $0.0193 |
| 5 h | 17 | $0.0214 / $0.0246 |

Typical buyer videos (20–90 min) cost $0.001–0.007, well under the $0.02 average target.

## Where "too long" starts

| Up-front headroom | Cap $0.02 (156 / 190 wpm) | Cap $0.05 (156 / 190 wpm) |
|---|---|---|
| 0.6 (current) | 2.25 h / 1.92 h | 5.33 h / 4.92 h |
| 0.8 | 2.83 h / 2.58 h | 7.17 h / 6.42 h |
| 1.0 | 3.67 h / 3.17 h | 8.83 h / 8.00 h |

In every case above, no video that passed the up-front check was stopped mid-way.

**What limits length today is the cautious up-front check, not real cost.** At $0.02 with headroom 0.6, a 2-hour
fast podcast is refused although it would really cost about $0.010. Raising the headroom to 0.8 keeps the
$0.02 cap and allows about 2.6–2.8 h. Raising the cap to $0.05 allows about 5 h.

Re-run the simulation with: `python docs/cap_sim.py`.

## How Apify bills a pay-per-event Actor (from Apify's docs, read 2026-12-07)

Sources: docs.apify.com `platform/actors/publishing/monetize`, `.../monetize/pay-per-event`,
`.../monetize/monthly-payouts`, `legal/general-terms-and-conditions`.

- **The developer pays the platform usage.** "For pay-per-event Actors, Apify deducts platform usage costs from your
  payout." That covers compute, proxy and storage. Buyers pay only the events (unless platform costs are passed on,
  which Apify advises against).
- **Profit = 0.8 × revenue − platform costs.** "Apify keeps 20% of your Actor's revenue as a commission." So a $0.20
  video earns $0.16 before platform costs. Claude's API cost is billed separately by Anthropic.
- **Free-plan buyers bring no revenue.** "Users on the free plan are excluded... They don't bring you revenue and Apify
  covers their platform usage costs." Our AI cost for them is still ours, so free-plan runs are limited to 3 videos
  (`FREE_PLAN_MAX_VIDEOS` in `src/main.py`). Apify requires such limits to be stated up front and handled gracefully.
- **Enable the `apify-actor-start` synthetic event:** Apify then covers the first 5 seconds of compute of every run.
- **The per-run spending limit** (`ACTOR_MAX_TOTAL_CHARGE_USD`) is handled by the SDK. Set a minimum
  (`minimalMaxTotalChargeUsd`) of at least $0.20 so a buyer can't set a limit too low for one video.
- **Losses don't spread:** a PPE Actor with negative profit in a month counts as $0, not against other Actors.
- **Payouts need KYC:** completed billing details, a payment method, and identity verification with a photo of a legal
  ID whose name matches. Invoices are issued on the 11th of each month for the previous month.
- **Age:** "Personal Accounts must be created by humans, and you must be at least 18 years old."

At $0.20 per video the margin is wide: $0.16 after commission, against ≤ $0.02 AI + platform budget.
