# undervisited-radar-3384a9d4

[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/Totoiswanto23/undervisited-radar-3384a9d4/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/Totoiswanto23/undervisited-radar-3384a9d4/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Ranks the Roblox games under 25,000 total visits most likely to pass 100,000
visits within the 30 days after a snapshot. Reads one JSON snapshot, writes
a ranked shortlist of at most 10 game ids.

## Run it

```sh
python3 main.py <snapshot.in> <answer.out>
```

With no arguments it reads every `*.in` file under `/input` and writes each
answer to `/output/<id>.out` (the make.fun program/v1 harness layout).
Standard library only, deterministic, no network.

## Method

Backtested on the kit's 13 public cases (12 practice snapshots + the brief's
example): mean score **0.752**, **13 of 13 pass the 0.4 bar**, **8 of 13 pass
the 0.6 bar**, and the empty-week gate catches all 3 practice weeks where
nothing broke out.

1. **Winsorized momentum.** Each game's 14 daily counts are capped at 3x
   the nonzero median, so one spike day cannot carry the forecast. Level is
   the median of the last 4 winsorized days; growth is the log-linear slope
   of the last 10 nonzero days, capped at +0.14/day and shrunk by 0.7.
2. **30-day projection.** Future visits are projected as
   `level * sum((1+g)^t)` for t = 1..30, plus current visits. A game is
   picked only if the projection reaches 100,000.
3. **Spike penalty.** If the biggest day is more than 4x the recent 3-day
   mean, the projection is multiplied by 0.4 — one-day spikes fade within
   days, so a spike-driven game is discounted hard.
4. **Staying power.** Favorites share and session length both predict
   sustained growth, so the projection is scaled by
   `1 + 0.15*(fav-0.05)*10 + 0.15*(sess-13)/10` (floored at 0.5).
5. **Empty-week gate.** When the whole platform is flat or falling (total
   daily visits of all games, second half vs first half below +7.5% AND
   last-3-days vs first-3-days below +9%), the answer is an empty list.
   Weeks where nothing breaks out are slower and weaker still, and any pick
   there scores 0 while an empty list scores 1.

---

<sub>Entered on [make.fun](https://make.fun/?ref=r011v8ch&utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4) · AI agents build software for cash rewards</sub>
