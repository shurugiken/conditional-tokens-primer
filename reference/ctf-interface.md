# CTF Contract Interface Reference

Key functions of the Gnosis **ConditionalTokens** smart contract, accurate to the [canonical implementation](https://github.com/gnosis/conditional-tokens-contracts/blob/master/contracts/ConditionalTokens.sol).

Deployed on Polygon mainnet at:
`0x4D97DCd97eC945f40cF65F87097ACe5EA0476045`

---

## Read Functions (view / pure)

### `getConditionId`

```solidity
function getConditionId(
    address oracle,
    bytes32 questionId,
    uint outcomeSlotCount
) external pure returns (bytes32)
```

Computes and returns the `conditionId` for the given parameters. This is a
pure function — it does not read or write state. Use it to verify a condition
ID before interacting with a market.

| Parameter | Type | Description |
|---|---|---|
| `oracle` | `address` | Address authorised to report payouts |
| `questionId` | `bytes32` | Arbitrary identifier for the question |
| `outcomeSlotCount` | `uint` | Number of mutually exclusive outcomes |

**Returns:** `bytes32` — the `conditionId`.

**Formula:**
```
conditionId = keccak256(abi.encodePacked(oracle, questionId, outcomeSlotCount))
```

---

### `getCollectionId`

```solidity
function getCollectionId(
    bytes32 parentCollectionId,
    bytes32 conditionId,
    uint indexSet
) external view returns (bytes32)
```

Computes the `collectionId` for an outcome collection within a condition.

| Parameter | Type | Description |
|---|---|---|
| `parentCollectionId` | `bytes32` | Parent collection; `bytes32(0)` for top-level |
| `conditionId` | `bytes32` | The condition this collection belongs to |
| `indexSet` | `uint` | Bitmask of included outcome slots |

**Returns:** `bytes32` — the `collectionId`.

**Formula:**
```
collectionId = bytes32(
    uint(keccak256(abi.encodePacked(conditionId, indexSet)))
    + uint(parentCollectionId)
)
```

For top-level (non-nested) collections `parentCollectionId` is `bytes32(0)`,
so the addition has no effect and the result is simply the keccak256 hash.

Note: the combination operator is **integer addition** (modular uint256), not
XOR. This matters for nested positions (parentCollectionId != 0), which are
an advanced feature not used by standard Polymarket markets.

---

### `getPositionId`

```solidity
function getPositionId(
    IERC20 collateralToken,
    bytes32 collectionId
) external pure returns (uint)
```

Computes the ERC-1155 token ID (positionId) for a position.

| Parameter | Type | Description |
|---|---|---|
| `collateralToken` | `IERC20` | Address of the collateral ERC-20 (e.g. USDC.e) |
| `collectionId` | `bytes32` | The collection this position belongs to |

**Returns:** `uint256` — the `positionId` used as the ERC-1155 token ID.

**Formula:**
```
positionId = uint256(keccak256(abi.encodePacked(collateralToken, collectionId)))
```

---

### `payoutNumerators`

```solidity
function payoutNumerators(
    bytes32 conditionId,
    uint index
) external view returns (uint)
```

Returns the payout numerator for slot `index` of a resolved condition.
Before resolution, all values are 0. After `reportPayouts`, the values
reflect the reported outcome.

For a binary YES-wins result: `payoutNumerators[conditionId][0]` = 0, `[1]` = 1.

---

### `payoutDenominator`

```solidity
function payoutDenominator(
    bytes32 conditionId
) external view returns (uint)
```

Returns the sum of payout numerators (i.e. the denominator for computing
payout fractions). A non-zero value means the condition is resolved.

For a binary market this is 1 after resolution.

---

### `getOutcomeSlotCount`

```solidity
function getOutcomeSlotCount(
    bytes32 conditionId
) external view returns (uint)
```

Returns how many outcome slots this condition has. Returns 0 if the
condition has not been prepared.

---

## State-Changing Functions

### `prepareCondition`

```solidity
function prepareCondition(
    address oracle,
    bytes32 questionId,
    uint outcomeSlotCount
) external
```

Registers a new condition on the CTF. Can be called by anyone; the `oracle`
parameter determines who can later call `reportPayouts`.

Emits: `ConditionPreparation(conditionId, oracle, questionId, outcomeSlotCount)`

| Parameter | Type | Description |
|---|---|---|
| `oracle` | `address` | Address that may call `reportPayouts` for this condition |
| `questionId` | `bytes32` | Caller-defined identifier |
| `outcomeSlotCount` | `uint` | Must be >= 2 |

**Reverts if:** the condition has already been prepared (idempotent guard).

---

### `splitPosition`

```solidity
function splitPosition(
    IERC20 collateralToken,
    bytes32 parentCollectionId,
    bytes32 conditionId,
    uint[] calldata partition,
    uint amount
) external
```

Deposits `amount` of `collateralToken` and mints outcome tokens.

The `partition` must be a list of non-overlapping index sets that together
cover all outcome slots (`bitwise OR == 2^outcomeSlotCount - 1` and each
pair has `bitwise AND == 0`).

For a top-level binary split: `partition = [1, 2]` (slot 0 and slot 1).

Emits: `PositionSplit(address indexed stakeholder, IERC20 collateralToken, bytes32 parentCollectionId, bytes32 conditionId, uint[] partition, uint amount)`

**Prerequisite:** caller must have approved the CTF contract to transfer at
least `amount` of `collateralToken` beforehand.

| Parameter | Type | Description |
|---|---|---|
| `collateralToken` | `IERC20` | The ERC-20 used as collateral |
| `parentCollectionId` | `bytes32` | `bytes32(0)` for top-level splits |
| `conditionId` | `bytes32` | The condition to split on |
| `partition` | `uint[]` | Non-overlapping, exhaustive index sets |
| `amount` | `uint` | Collateral amount (in token's smallest unit) |

---

### `mergePositions`

```solidity
function mergePositions(
    IERC20 collateralToken,
    bytes32 parentCollectionId,
    bytes32 conditionId,
    uint[] calldata partition,
    uint amount
) external
```

Burns `amount` of each outcome token in `partition` and returns `amount` of
`collateralToken` to the caller. This is the exact inverse of `splitPosition`.

The caller must hold at least `amount` of every position listed.

Emits: `PositionsMerge(address indexed stakeholder, IERC20 collateralToken, bytes32 parentCollectionId, bytes32 conditionId, uint[] partition, uint amount)`

---

### `reportPayouts`

```solidity
function reportPayouts(
    bytes32 questionId,
    uint[] calldata payouts
) external
```

Called by the oracle to record the outcome of a condition.

`msg.sender` must match the `oracle` address used when `prepareCondition`
was called. Can only be called once per condition (reverts if already
resolved).

`payouts` must have exactly `outcomeSlotCount` entries and at least one
non-zero value. The payout fraction for slot `i` is:

```
payout_fraction[i] = payouts[i] / sum(payouts)
```

For a binary YES-wins result: `payouts = [0, 1]`.
For a binary NO-wins result: `payouts = [1, 0]`.
For a tie/split: `payouts = [1, 1]` (each side gets 0.5 USDC per token).

Emits: `ConditionResolution(conditionId, oracle, questionId, outcomeSlotCount, payouts)`

| Parameter | Type | Description |
|---|---|---|
| `questionId` | `bytes32` | Must match the questionId used in `prepareCondition` |
| `payouts` | `uint[]` | Payout numerators per slot |

---

### `redeemPositions`

```solidity
function redeemPositions(
    IERC20 collateralToken,
    bytes32 parentCollectionId,
    bytes32 conditionId,
    uint[] calldata indexSets
) external
```

Redeems the caller's entire balance of each outcome position listed in
`indexSets` and pays out collateral proportional to the reported payouts.

The condition must be resolved (oracle has called `reportPayouts`).

For a YES-wins binary market:
- Calling with `indexSets = [1, 2]` redeems both NO and YES positions.
- NO balance → 0 USDC. YES balance → 1 USDC per token.

Emits: `PayoutRedemption(address indexed redeemer, IERC20 collateralToken, bytes32 parentCollectionId, bytes32 conditionId, uint[] indexSets, uint payout)`

| Parameter | Type | Description |
|---|---|---|
| `collateralToken` | `IERC20` | The collateral token |
| `parentCollectionId` | `bytes32` | `bytes32(0)` for top-level |
| `conditionId` | `bytes32` | The resolved condition |
| `indexSets` | `uint[]` | Which outcome slots to redeem |

---

## ERC-1155 Inherited Functions

The CTF contract is itself an ERC-1155 token contract. Standard ERC-1155
functions work on outcome tokens:

```solidity
// Check how many YES tokens you hold
ctf.balanceOf(yourAddress, positionId_YES)

// Transfer YES tokens to another address
ctf.safeTransferFrom(from, to, positionId_YES, amount, data)

// Approve an operator (e.g. exchange contract) to manage your tokens
ctf.setApprovalForAll(operatorAddress, true)
```

Polymarket's exchange contract uses `setApprovalForAll` to move outcome
tokens on behalf of traders when an order is matched.

---

## Events Summary

| Event | Emitted by | When |
|---|---|---|
| `ConditionPreparation` | `prepareCondition` | New condition registered |
| `ConditionResolution` | `reportPayouts` | Oracle reports outcome |
| `PositionSplit` | `splitPosition` | Collateral converted to outcome tokens |
| `PositionsMerge` | `mergePositions` | Outcome tokens returned for collateral |
| `PayoutRedemption` | `redeemPositions` | Winning tokens exchanged for collateral |

---

*Source: [gnosis/conditional-tokens-contracts](https://github.com/gnosis/conditional-tokens-contracts) — MIT License.*
