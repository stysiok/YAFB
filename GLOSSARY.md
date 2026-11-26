# YAFB

A bot that buys the smallest possible amount of one randomly chosen cryptocurrency once a day, as a slow, automatic way to accumulate coins.

## Language

**Run**:
One daily execution of the bot, ending in exactly one Outcome.
_Avoid_: Job, investment, cycle

**Coin**:
A cryptocurrency the user wants to accumulate, named by its common symbol (BTC, ETH, DOGE).
_Avoid_: Asset, crypto, cryptocurrency, token

**Watchlist**:
The Coins the user has configured as candidates for buying.
_Avoid_: Coins list, settings, portfolio

**Pair**:
The exchange's market for trading a Coin against EUR (BTC is traded on the XBT/EUR Pair).
_Avoid_: Ticker, key, market

**Budget**:
The user's entire EUR balance on the exchange at the moment of a Run.
_Avoid_: Funds, balance, wallet

**Minimum Order**:
The smallest volume of a Coin the exchange accepts for its Pair, considering both the minimum volume and the minimum cost.
_Avoid_: Fraction, order min, smallest buy

**Affordable**:
A Coin whose Minimum Order, plus a safety margin for fees and price movement, fits within the Budget.

**Pick**:
The Coin chosen for a Run, drawn uniformly at random from the Affordable Coins.
_Avoid_: Selection, choice

**Practice Run**:
A Run in which the exchange validates the order but does not execute it. The default.
_Avoid_: Dry run, test mode, simulation

**Live Run**:
A Run in which the order is actually placed and money is spent.

**Outcome**:
How a Run ended: Bought, Practised, Budget Too Low, or Failed. Every Outcome is reported to the user.
_Avoid_: Result, status
