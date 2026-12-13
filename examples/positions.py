"""
examples/positions.py

Educational: compute Gnosis Conditional Tokens Framework (CTF) identifiers
and show the call shapes for splitPosition, mergePositions, and redeemPositions.

This script is READ-ONLY. It computes IDs from scratch and prints the ABI call
shapes you would send to the CTF contract. No transactions are sent; no wallet
or funds are required.

Requires: web3>=7.0  (pip install "web3>=7.0")

Contract address (Polygon mainnet):
    0x4D97DCd97eC945f40cF65F87097ACe5EA0476045

Reference:
    https://github.com/gnosis/conditional-tokens-contracts
    https://docs.gnosis.io/conditionaltokens/
"""

from web3 import Web3

# ---------------------------------------------------------------------------
# Network / contract constants
# ---------------------------------------------------------------------------

# CTF contract on Polygon mainnet
CTF_ADDRESS = "0x4D97DCd97eC945f40cF65F87097ACe5EA0476045"

# USDC.e (bridged USDC) on Polygon — the collateral used by Polymarket
# Native USDC address: 0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359
# Polymarket uses USDC.e:  0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174
USDC_E_ADDRESS = "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174"

# ---------------------------------------------------------------------------
# Example condition inputs
# In production these come from the market creator / Polymarket API.
# ---------------------------------------------------------------------------

# Oracle address: the account authorised to call reportPayouts().
# Polymarket uses a UMA-based resolver.
ORACLE_ADDRESS = "0xCB1822859cEF82Cd2Eb4E6276C7916e692995130"

# questionId: an arbitrary bytes32 tag for this specific question.
# Polymarket derives it by hashing the question string through their system.
# Here we use a hardcoded example value.
QUESTION_ID = "0x" + "ab" * 32  # 32-byte placeholder

# Number of outcome slots (2 = binary YES/NO market)
OUTCOME_SLOT_COUNT = 2

# By Polymarket convention: slot 0 = NO, slot 1 = YES.
# Index sets are bitmasks:
#   NO  collection: bit 0 set → 0b01 = 1
#   YES collection: bit 1 set → 0b10 = 2
INDEX_SET_NO  = 1  # binary: 01
INDEX_SET_YES = 2  # binary: 10


# ---------------------------------------------------------------------------
# ID computation helpers
# These replicate the on-chain logic in Solidity (keccak256 of packed args).
# ---------------------------------------------------------------------------

def get_condition_id(oracle: str, question_id: str, outcome_slot_count: int) -> str:
    """
    Compute the conditionId for a prepared condition.

    Mirrors the Solidity:
        keccak256(abi.encodePacked(oracle, questionId, outcomeSlotCount))

    The conditionId is the primary key for a condition on the CTF contract.
    It is deterministic — anyone can recompute it from the public inputs.

    Args:
        oracle:             Address of the account that will report payouts.
        question_id:        32-byte hex string identifying the question.
        outcome_slot_count: Number of mutually exclusive outcomes.

    Returns:
        Hex string (0x...) of the 32-byte condition ID.
    """
    oracle_bytes   = Web3.to_bytes(hexstr=oracle)          # 20 bytes (address)
    question_bytes = Web3.to_bytes(hexstr=question_id)     # 32 bytes (bytes32)
    # outcomeSlotCount is encoded as uint256 (32 bytes, big-endian)
    slot_count_bytes = outcome_slot_count.to_bytes(32, byteorder="big")

    packed = oracle_bytes + question_bytes + slot_count_bytes
    return "0x" + Web3.keccak(packed).hex()


def get_collection_id(condition_id: str, index_set: int) -> str:
    """
    Compute the collectionId for a top-level outcome collection.

    Mirrors the Solidity CTHelpers formula for parentCollectionId == bytes32(0):
        bytes32(uint(keccak256(abi.encodePacked(conditionId, indexSet))) + uint(parentCollectionId))

    When parentCollectionId is zero (the top-level case, which covers all
    standard Polymarket markets), the addition has no effect and the result
    is simply the keccak256 hash.

    For nested positions (parentCollectionId != 0) the on-chain formula adds
    the parent collection ID as a uint256 — this function does not model that
    case, as nested positions are not used by Polymarket.

    Args:
        condition_id: The 32-byte conditionId (hex string).
        index_set:    Bitmask of included outcome slots (e.g. 1 for NO, 2 for YES).

    Returns:
        Hex string (0x...) of the 32-byte collection ID.
    """
    condition_bytes = Web3.to_bytes(hexstr=condition_id)   # 32 bytes
    index_set_bytes = index_set.to_bytes(32, byteorder="big")  # uint256

    packed = condition_bytes + index_set_bytes
    return "0x" + Web3.keccak(packed).hex()


def get_position_id(collateral_token: str, collection_id: str) -> str:
    """
    Compute the positionId (ERC-1155 token ID) for an outcome position.

    Mirrors the Solidity:
        uint256(keccak256(abi.encodePacked(collateralToken, collectionId)))

    The positionId is the uint256 used as the ERC-1155 token ID in the
    CTF contract. `balanceOf(user, positionId)` returns how many of these
    outcome tokens the user holds.

    Args:
        collateral_token: Address of the collateral ERC-20 (e.g. USDC.e).
        collection_id:    The 32-byte collectionId (hex string).

    Returns:
        Hex string (0x...) of the 32-byte position ID.
        Convert to int via int(position_id, 16) to pass to ERC-1155 balanceOf.
    """
    token_bytes      = Web3.to_bytes(hexstr=collateral_token)  # 20 bytes (address)
    collection_bytes = Web3.to_bytes(hexstr=collection_id)     # 32 bytes

    packed = token_bytes + collection_bytes
    return "0x" + Web3.keccak(packed).hex()


# ---------------------------------------------------------------------------
# Call-shape builders
# These return Python dicts representing the ABI-encoded call you would send
# via web3.py (e.g. contract.functions.splitPosition(...).build_transaction()).
# They do NOT send transactions.
# ---------------------------------------------------------------------------

def split_position_call(
    collateral_token: str,
    parent_collection_id: str,
    condition_id: str,
    partition: list[int],
    amount: int,
) -> dict:
    """
    Build the call shape for CTF.splitPosition().

    splitPosition deposits `amount` of `collateral_token` into the CTF and
    mints outcome tokens for each entry in `partition`.

    For a top-level binary split:
      - parentCollectionId = bytes32(0)  (no parent condition)
      - partition          = [1, 2]      (NO index set, YES index set)
      - amount             = USDC amount in 6-decimal units (e.g. 1_000_000 = 1 USDC)

    After the call the caller holds:
      - `amount` units of positionId_NO
      - `amount` units of positionId_YES

    Before calling splitPosition, the caller must approve the CTF contract
    to spend at least `amount` of the collateral token:
        usdc.functions.approve(CTF_ADDRESS, amount).transact()

    Args:
        collateral_token:     ERC-20 collateral address.
        parent_collection_id: Parent collection (bytes32(0) for top-level).
        condition_id:         The condition being split.
        partition:            List of index sets (mutually exclusive, covers all slots).
        amount:               Amount of collateral to deposit (smallest unit).

    Returns:
        Dict with function name and arguments for inspection / logging.
    """
    return {
        "function": "splitPosition",
        "args": {
            "collateralToken":    collateral_token,
            "parentCollectionId": parent_collection_id,
            "conditionId":        condition_id,
            "partition":          partition,
            "amount":             amount,
        },
        "note": (
            "Caller must have approved CTF to spend `amount` of collateralToken. "
            "Result: caller receives `amount` of each outcome token in partition."
        ),
    }


def merge_positions_call(
    collateral_token: str,
    parent_collection_id: str,
    condition_id: str,
    partition: list[int],
    amount: int,
) -> dict:
    """
    Build the call shape for CTF.mergePositions().

    mergePositions is the inverse of splitPosition. The caller burns `amount`
    of each outcome token in `partition` and receives `amount` of collateral
    back.

    This requires holding *all* sides of the partition. For a binary market
    you must hold both YES and NO tokens.

    Args:
        collateral_token:     ERC-20 collateral address.
        parent_collection_id: Parent collection (bytes32(0) for top-level).
        condition_id:         The condition being merged.
        partition:            Same partition used when splitting.
        amount:               Number of tokens to burn from each slot.

    Returns:
        Dict with function name and arguments for inspection / logging.
    """
    return {
        "function": "mergePositions",
        "args": {
            "collateralToken":    collateral_token,
            "parentCollectionId": parent_collection_id,
            "conditionId":        condition_id,
            "partition":          partition,
            "amount":             amount,
        },
        "note": (
            "Caller must hold `amount` of every outcome token in partition. "
            "Result: caller loses all those tokens and receives `amount` of collateral."
        ),
    }


def redeem_positions_call(
    collateral_token: str,
    parent_collection_id: str,
    condition_id: str,
    index_sets: list[int],
) -> dict:
    """
    Build the call shape for CTF.redeemPositions().

    redeemPositions can be called after the oracle has resolved the condition
    (reportPayouts has been called). It burns any outcome tokens the caller
    holds for this condition and pays out collateral proportionally to the
    reported payout numerators.

    For a binary market where YES won (payouts = [0, 1]):
      - YES token holders receive 1 USDC per token.
      - NO  token holders receive 0 USDC per token.

    The caller does not need to specify an amount — the CTF redeems their
    entire balance of each position listed in index_sets.

    Args:
        collateral_token:     ERC-20 collateral address.
        parent_collection_id: Parent collection (bytes32(0) for top-level).
        condition_id:         The resolved condition.
        index_sets:           Which outcome slots to redeem (typically all: [1, 2]).

    Returns:
        Dict with function name and arguments for inspection / logging.
    """
    return {
        "function": "redeemPositions",
        "args": {
            "collateralToken":    collateral_token,
            "parentCollectionId": parent_collection_id,
            "conditionId":        condition_id,
            "indexSets":          index_sets,
        },
        "note": (
            "Condition must be resolved (oracle called reportPayouts). "
            "The CTF redeems the caller's full balance of each listed position."
        ),
    }


# ---------------------------------------------------------------------------
# Main: compute IDs and print everything
# ---------------------------------------------------------------------------

def main() -> None:
    print("="*65)
    print("Gnosis Conditional Tokens Framework — Position ID Demo")
    print("="*65)

    # ------------------------------------------------------------------
    # 1. Condition ID
    # ------------------------------------------------------------------
    condition_id = get_condition_id(ORACLE_ADDRESS, QUESTION_ID, OUTCOME_SLOT_COUNT)

    print("\n--- Condition ---")
    print(f"  oracle             : {ORACLE_ADDRESS}")
    print(f"  questionId         : {QUESTION_ID}")
    print(f"  outcomeSlotCount   : {OUTCOME_SLOT_COUNT}")
    print(f"  conditionId        : {condition_id}")

    # ------------------------------------------------------------------
    # 2. Collection IDs (one per outcome)
    # ------------------------------------------------------------------
    collection_id_no  = get_collection_id(condition_id, INDEX_SET_NO)
    collection_id_yes = get_collection_id(condition_id, INDEX_SET_YES)

    print("\n--- Collections ---")
    print(f"  NO  (indexSet={INDEX_SET_NO}, 0b{INDEX_SET_NO:02b}): {collection_id_no}")
    print(f"  YES (indexSet={INDEX_SET_YES}, 0b{INDEX_SET_YES:02b}): {collection_id_yes}")

    # ------------------------------------------------------------------
    # 3. Position IDs (ERC-1155 token IDs)
    # ------------------------------------------------------------------
    position_id_no  = get_position_id(USDC_E_ADDRESS, collection_id_no)
    position_id_yes = get_position_id(USDC_E_ADDRESS, collection_id_yes)

    print("\n--- Position IDs (ERC-1155 token IDs) ---")
    print(f"  collateral : {USDC_E_ADDRESS}  (USDC.e)")
    print(f"  NO  token  : {position_id_no}")
    print(f"  YES token  : {position_id_yes}")
    print()
    print("  These uint256 IDs are what you pass to ERC-1155 balanceOf():")
    print(f"    ctf.balanceOf(your_address, int('{position_id_yes}', 16))")

    # ------------------------------------------------------------------
    # 4. Call shapes
    # ------------------------------------------------------------------
    EXAMPLE_AMOUNT = 10_000_000  # 10 USDC (USDC has 6 decimals → 10 * 1e6)
    NULL_PARENT    = "0x" + "00" * 32  # bytes32(0) — top-level split, no parent
    FULL_PARTITION = [INDEX_SET_NO, INDEX_SET_YES]  # split into both slots

    print("\n" + "="*65)
    print("Call Shapes (not sent — for reference only)")
    print("="*65)

    split = split_position_call(
        collateral_token=USDC_E_ADDRESS,
        parent_collection_id=NULL_PARENT,
        condition_id=condition_id,
        partition=FULL_PARTITION,
        amount=EXAMPLE_AMOUNT,
    )
    print(f"\n[1] {split['function']}")
    for k, v in split["args"].items():
        print(f"      {k}: {v}")
    print(f"    note: {split['note']}")

    merge = merge_positions_call(
        collateral_token=USDC_E_ADDRESS,
        parent_collection_id=NULL_PARENT,
        condition_id=condition_id,
        partition=FULL_PARTITION,
        amount=EXAMPLE_AMOUNT,
    )
    print(f"\n[2] {merge['function']}")
    for k, v in merge["args"].items():
        print(f"      {k}: {v}")
    print(f"    note: {merge['note']}")

    redeem = redeem_positions_call(
        collateral_token=USDC_E_ADDRESS,
        parent_collection_id=NULL_PARENT,
        condition_id=condition_id,
        index_sets=FULL_PARTITION,
    )
    print(f"\n[3] {redeem['function']}")
    for k, v in redeem["args"].items():
        print(f"      {k}: {v}")
    print(f"    note: {redeem['note']}")

    print("\n" + "="*65)
    print("To send real transactions with web3.py (v7+):")
    print("""
  from web3 import Web3
  from web3.middleware import ExtraDataToPOAMiddleware

  w3 = Web3(Web3.HTTPProvider("https://1rpc.io/matic"))
  w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)

  # Load the CTF ABI from Gnosis GitHub or etherscan, then:
  ctf = w3.eth.contract(address=CTF_ADDRESS, abi=CTF_ABI)

  # Before splitting, approve collateral spend:
  usdc.functions.approve(CTF_ADDRESS, amount).transact({"from": your_address})

  # Then split:
  ctf.functions.splitPosition(
      collateral_token,
      parent_collection_id,
      condition_id,
      partition,
      amount,
  ).transact({"from": your_address})
""")
    print("="*65)


if __name__ == "__main__":
    main()
