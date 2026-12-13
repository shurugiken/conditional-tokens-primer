# Conditional Tokens Primer

## What it does

An educational guide to the **Gnosis Conditional Tokens Framework (CTF)**, the smart contract system that powers binary prediction markets like Polymarket.

> **Note:** This is a reference and educational repository, not a production service or financial advice.

---

## Table of Contents

1. [What it does](#what-it-does)
2. [What Is the CTF?](#what-is-the-ctf)
3. [Core Concepts](#core-concepts)
   - [Conditions](#conditions)
   - [Outcome Slots and Collections](#outcome-slots-and-collections)
   - [Position IDs](#position-ids)
4. [The Lifecycle: Split, Merge, Redeem](#the-lifecycle-split-merge-redeem)
5. [Binary YES/NO Market Example](#binary-yesno-market-example)
6. [On-Chain Diagram](#on-chain-diagram)
7. [Key Contract Functions](#key-contract-functions)
8. [Running the Examples](#running-the-examples)
9. [Current limitations](#current-limitations)
10. [What's next](#whats-next)
11. [Further Reading](#further-reading)

---

## What Is the CTF?

The **Gnosis Conditional Tokens Framework** is a set of ERC-1155 smart contracts that let anyone create *conditional tokens*, tokens whose value depends on the outcome of a real-world event.

When Polymarket creates a market like "Will the Fed cut rates in July?", it uses the CTF under the hood:

- You deposit USDC (the *collateral*).
- The CTF mints two tokens: **YES** and **NO**.
- After the event resolves, winners redeem their tokens for USDC; losers get nothing.

The CTF is permissionless and non-custodial. The oracle (resolver) only decides *who won*. The payouts happen automatically on-chain.

---

## Core Concepts

### Conditions

A **condition** represents a question with a fixed number of possible outcomes. It is created by calling `prepareCondition` on the CTF contract.

A condition is identified by its **condition ID**, which is a hash of three inputs:

```
conditionId = keccak256(oracle, questionId, outcomeSlotCount)
```

| Input | Description |
|---|---|
| `oracle` | The address that will report the result (e.g. a UMA or Polymarket resolver) |
| `questionId` | An arbitrary bytes32 identifier for the specific question |
| `outcomeSlotCount` | Number of mutually exclusive outcomes (2 for YES/NO) |

The oracle address and question ID are chosen by whoever prepares the condition. Once prepared, the condition lives on-chain forever. Anyone can build a market on top of it.

> **Example:** A binary question has `outcomeSlotCount = 2`, where slot 0 = NO and slot 1 = YES (by convention on Polymarket).

---

### Outcome Slots and Collections

Each outcome of a condition occupies an **outcome slot**, indexed starting from 0.

For a YES/NO market:

```
Slot 0 → NO
Slot 1 → YES
```

An **outcome collection** is a *subset* of outcome slots, represented as a bitmask called an **index set**.

```
Index set 0b01 (decimal 1) → {Slot 0} → the NO collection
Index set 0b10 (decimal 2) → {Slot 1} → the YES collection
```

The bitmask is just binary: bit N is set if slot N is included in the collection.

A **collection ID** uniquely identifies one outcome collection within one condition. The hash below is illustrative. Use the CTF contract's `getCollectionId` for on-chain lookups.

```
collectionId = keccak256(conditionId, indexSet)
```

For YES/NO this gives you two collection IDs, one for YES, one for NO.

---

### Position IDs

A **position** is the actual ERC-1155 token you hold. It combines:

1. A **collateral token** (e.g. USDC on Polygon)
2. An **outcome collection**

```
positionId = keccak256(collateralToken, collectionId)
```

This is a `uint256` used as the ERC-1155 token ID. Your wallet balance of that token ID is how many outcome tokens you hold.

For a single YES/NO market you end up with two position IDs:

- `positionId_YES = keccak256(USDC_address, collectionId_YES)`
- `positionId_NO  = keccak256(USDC_address, collectionId_NO)`

---

## The Lifecycle: Split, Merge, Redeem

There are three core operations:

### 1. `splitPosition`: Deposit collateral, receive outcome tokens

You deposit N USDC and receive N YES tokens *and* N NO tokens.

```
      N USDC
        │
        ▼
  ┌─────────────┐
  │  CTF split  │
  └──────┬──────┘
         │
   ┌─────┴─────┐
   ▼           ▼
 N YES      N NO
 tokens    tokens
```

At this point, `YES + NO = 1.00 USDC` in total value. The market price of YES and NO tokens fluctuates between 0 and 1 based on what traders believe the probability is.

### 2. `mergePositions`: Return outcome tokens, reclaim collateral

The reverse of split. You hand back N YES tokens *and* N NO tokens to get N USDC back. This is only possible if you hold both sides.

```
 N YES      N NO
 tokens    tokens
   │           │
   └─────┬─────┘
         ▼
  ┌─────────────┐
  │  CTF merge  │
  └──────┬──────┘
         │
         ▼
       N USDC
```

Merging is used by market makers who want to exit a full position, or by anyone who bought both sides and wants their collateral back.

### 3. `redeemPositions`: Claim payout after resolution

After the oracle reports the result, winners redeem their tokens for USDC.

```
Oracle reports: YES won

N YES tokens  →  N USDC  ✓
N NO  tokens  →  0 USDC  ✗
```

The CTF distributes collateral proportionally to the payout reported by the oracle. For a binary market the oracle reports `[0, 1]` (NO=0%, YES=100%) or `[1, 0]` (NO=100%, YES=0%).

---

## Binary YES/NO Market Example

Let's trace a complete example end to end.

**Question:** "Will the Fed cut rates in July 2025?"

### Step 1: Prepare the condition

```
oracle        = 0xCB1822859cEF82Cd2Eb4E6276C7916e692995130  (Polymarket UMA resolver)
questionId    = 0xabc123...  (hash of the question string)
outcomeSlots  = 2

conditionId = keccak256(oracle, questionId, 2)
```

### Step 2: Trader buys YES

Polymarket's exchange (CLOB) matches a buyer and seller. Internally:

1. Liquidity providers call `splitPosition` to mint YES and NO tokens from USDC.
2. YES tokens are sold to buyers; NO tokens are held or sold separately.
3. The YES token trades at, say, $0.72, implying 72% probability.

### Step 3: Market resolves

The Fed cuts rates. Oracle calls `reportPayouts(questionId, [0, 1])`:

- Slot 0 (NO) gets payout numerator 0.
- Slot 1 (YES) gets payout numerator 1.

### Step 4: Redeem

YES holders call `redeemPositions`. Each YES token redeems for exactly 1 USDC.
NO holders receive 0 USDC.

### Complete Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                    CONDITION LIFECYCLE                          │
│                                                                 │
│  prepareCondition()                                             │
│       │                                                         │
│       ▼                                                         │
│  conditionId = keccak256(oracle, questionId, 2)                 │
│       │                                                         │
│       ├──────────────────────────────────────────────┐          │
│       │                                              │          │
│  collectionId_NO                            collectionId_YES    │
│  = keccak256(conditionId, 0b01)             = keccak256(conditionId, 0b10)  │
│       │                                              │          │
│  positionId_NO                              positionId_YES      │
│  = keccak256(USDC, collectionId_NO)         = keccak256(USDC, collectionId_YES)  │
│       │                                              │          │
│       └──────────────────────────────────────────────┘          │
│                             │                                   │
│                    splitPosition()                              │
│                    USDC → YES + NO tokens                       │
│                             │                                   │
│                   [trading happens]                             │
│                             │                                   │
│                    reportPayouts()  ← oracle                    │
│                             │                                   │
│                    redeemPositions()                            │
│                    winners → USDC                               │
└─────────────────────────────────────────────────────────────────┘
```

---

## On-Chain Diagram

All CTF state lives in a single deployed contract (one per network). On Polygon:

```
┌────────────────────────────────────────────────────┐
│       ConditionalTokens Contract (Polygon)          │
│                                                    │
│  payoutNumerators[conditionId][slot]               │
│  payoutDenominator[conditionId]                    │
│  balanceOf(address, positionId)   ← ERC-1155       │
└────────────────────────────────────────────────────┘
         ▲                ▲
         │                │
   Oracle calls      Users call
  reportPayouts()   split/merge/redeem
```

The contract address on Polygon mainnet is:
`0x4D97DCd97eC945f40cF65F87097ACe5EA0476045`

---

## Key Contract Functions

See [`reference/ctf-interface.md`](reference/ctf-interface.md) for full signatures and parameter descriptions.

| Function | Who calls it | What it does |
|---|---|---|
| `prepareCondition` | Market creator | Registers a new condition on-chain |
| `getConditionId` | Anyone | Computes/verifies a condition ID |
| `getCollectionId` | Anyone | Computes a collection ID for a slot set |
| `getPositionId` | Anyone | Computes an ERC-1155 token ID |
| `splitPosition` | Token minter | Deposits collateral, mints outcome tokens |
| `mergePositions` | Token holder | Burns outcome tokens, reclaims collateral |
| `reportPayouts` | Oracle | Records the result after resolution |
| `redeemPositions` | Winner | Burns winning tokens, receives collateral |

---

## Running the Examples

### Prerequisites

- Python 3.10+
- `web3` library (v7)

```bash
pip install web3
```

### Run

```bash
python examples/positions.py
```

This script is **read-only**. It only computes IDs and shows the call shapes. It does not send any transactions or require a funded wallet.

For real transactions you would need:
- A funded Polygon wallet with the market's collateral token (USDC.e in this example)
- An allowance for the CTF contract to spend that collateral token
- A private key / signer

See the in-file comments for guidance.

---

## Current limitations

- The example uses a made-up question ID with two outcomes. You cannot pass in a real market.
- Collection and position IDs come from a simplified hash and will not match the chain. Ask the CTF contract for real ones.
- It prints what the split, merge and redeem calls look like. Nothing is sent, and nested collections are left out.

## What's next

- Add a `--question-id` flag that takes a 32-byte hex ID.

## Further Reading

- [Gnosis CTF Documentation](https://conditional-tokens.readthedocs.io/en/latest/)
- [Gnosis CTF GitHub](https://github.com/gnosis/conditional-tokens-contracts)
- [Polymarket Developer Docs](https://docs.polymarket.com/)
- [EIP-1155 Multi-Token Standard](https://eips.ethereum.org/EIPS/eip-1155)

---

*This repository is for educational purposes only. It is not financial advice and does not constitute an offer to trade. Always do your own research before interacting with DeFi protocols.*
