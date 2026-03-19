from __future__ import annotations
from typing import Optional, List
from shared.item import Item, ItemType


MAX_SLOTS  = 9   # 3×3 grid
HOTBAR_SLOTS = 2  # number of quick-access hotbar slots (first N slots of inventory)


class Inventory:
    """Manages a fixed-size list of item slots (None = empty)."""

    def __init__(self):
        self._slots: List[Optional[Item]] = [None] * MAX_SLOTS
        # Which hotbar slot is currently held (0 or 1)
        self.held_slot: int = 0

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def add_item(self, item: Item) -> bool:
        """
        Try to add *item* to the inventory.
        Stackable items are merged into an existing same-type slot first.
        Returns True if the item was successfully added, False if the
        inventory is full.
        """
        if item.stackable:
            # Find an existing slot with the same type and stack there
            for slot in self._slots:
                if slot is not None and slot.item_type == item.item_type:
                    slot.quantity += item.quantity
                    return True

        # Otherwise find an empty slot
        for i, slot in enumerate(self._slots):
            if slot is None:
                self._slots[i] = Item(item.item_type, item.quantity)
                return True

        return False  # Inventory full

    def remove_item(self, slot_idx: int) -> Optional[Item]:
        """Remove and return the item at *slot_idx*, or None if empty."""
        if 0 <= slot_idx < MAX_SLOTS:
            item = self._slots[slot_idx]
            self._slots[slot_idx] = None
            return item
        return None

    def get_slots(self) -> List[Optional[Item]]:
        """Return a *view* (not a copy) of all slots."""
        return self._slots

    @property
    def is_full(self) -> bool:
        return all(s is not None for s in self._slots)

    @property
    def item_count(self) -> int:
        return sum(1 for s in self._slots if s is not None)

    @property
    def held_item(self) -> Optional[Item]:
        """Return the item currently in the active hotbar slot, or None."""
        return self._slots[self.held_slot]

    def switch_held(self, slot_idx: int):
        """Switch the active hotbar slot (0 or 1)."""
        if 0 <= slot_idx < HOTBAR_SLOTS:
            self.held_slot = slot_idx

    def swap_slots(self, a: int, b: int):
        """Swap the items in slot a and slot b."""
        if 0 <= a < MAX_SLOTS and 0 <= b < MAX_SLOTS and a != b:
            self._slots[a], self._slots[b] = self._slots[b], self._slots[a]

