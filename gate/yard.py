import re
from collections import defaultdict

from .models import YardSlot

BLOCKS = ('A', 'B', 'C', 'D')
BAYS = tuple(range(1, 7))
ROWS = tuple(range(1, 5))
TIERS = tuple(range(1, 4))

SLOT_CODE_RE = re.compile(r'^([A-D])-(\d{2})-(\d{2})-(\d{2})$')


def parse_slot_code(slot_code):
    """Phân tích mã ô bãi 'A-04-02-01' -> ('A', 4, 2, 1), trả None nếu sai định dạng."""
    if not slot_code:
        return None
    m = SLOT_CODE_RE.match(str(slot_code).strip().upper())
    if not m:
        return None
    block = m.group(1)
    bay = int(m.group(2))
    row = int(m.group(3))
    tier = int(m.group(4))
    if bay not in BAYS or row not in ROWS or tier not in TIERS:
        return None
    return block, bay, row, tier


def is_valid_slot_code(slot_code):
    return parse_slot_code(slot_code) is not None


def build_stacks_by_block(slots):
    """Nhóm danh sách YardSlot theo khu -> {(bay, row): [slot_tier_1, slot_tier_2, slot_tier_3]}."""
    stacks_by_block = {b: defaultdict(list) for b in BLOCKS}
    for slot in slots:
        parsed = parse_slot_code(slot.slot_code)
        if not parsed:
            continue
        block, bay, row, tier = parsed
        stacks_by_block[block][(bay, row)].append((tier, slot))

    ordered = {}
    for block in BLOCKS:
        block_map = {}
        for key in sorted(stacks_by_block[block].keys()):
            tier_slots = sorted(stacks_by_block[block][key], key=lambda item: item[0])
            block_map[key] = [s for _, s in tier_slots]
        ordered[block] = block_map
    return ordered


def pick_lowest_free_slot_in_block(stacks_by_block, block_code, rng=None):
    """
    Chọn ô tầng thấp nhất còn trống của một chồng chưa đầy trong khu `block_code`.
    - Nếu truyền `rng` (vd. random): chọn ngẫu nhiên trong các chồng chưa đầy của khu.
    - Nếu không truyền `rng`: chọn chồng đầu tiên chưa đầy theo thứ tự bay -> hàng.
    Đảm bảo bất biến xếp chồng: mọi tầng thấp hơn của ô trả về đều đã có container.
    """
    block_stacks = stacks_by_block.get(block_code, {})
    candidates = []
    for key in sorted(block_stacks.keys()):
        tier_slots = block_stacks[key]
        lowest_free = next((s for s in tier_slots if not s.is_occupied), None)
        if lowest_free is not None:
            candidates.append(lowest_free)

    if not candidates:
        return None
    if rng is not None:
        return rng.choice(candidates)
    return candidates[0]


def find_next_free_slot(slots=None):
    """
    Trả về ô tầng thấp nhất còn trống của chồng đầu tiên chưa đầy,
    ưu tiên khu có tỷ lệ lấp đầy thấp nhất (hòa ưu tiên A -> B -> C -> D),
    sau đó theo thứ tự bay -> hàng -> tầng.
    """
    if slots is None:
        slots = list(YardSlot.objects.all())
    else:
        slots = list(slots)

    if not slots:
        return None

    stacks_by_block = build_stacks_by_block(slots)

    block_stats = []
    for block in BLOCKS:
        block_stacks = stacks_by_block[block]
        all_block_slots = [s for tier_list in block_stacks.values() for s in tier_list]
        total = len(all_block_slots)
        if total == 0:
            continue
        occupied = sum(1 for s in all_block_slots if s.is_occupied)
        rate = occupied / total
        block_stats.append((rate, block))

    block_stats.sort(key=lambda item: (item[0], item[1]))

    for _, block in block_stats:
        chosen = pick_lowest_free_slot_in_block(stacks_by_block, block, rng=None)
        if chosen is not None:
            return chosen

    return None


def check_stacking_invariant(slots=None):
    """Kiểm tra bất biến xếp chồng. Trả về danh sách slot_code vi phạm (rỗng nếu hợp lệ)."""
    if slots is None:
        slots = list(YardSlot.objects.all())
    else:
        slots = list(slots)

    stacks_by_block = build_stacks_by_block(slots)
    violations = []
    for block in BLOCKS:
        for _, tier_slots in stacks_by_block[block].items():
            seen_empty = False
            for slot in tier_slots:
                if not slot.is_occupied:
                    seen_empty = True
                elif seen_empty:
                    violations.append(slot.slot_code)
    return violations


def build_yard_map(highlight=None, slots=None):
    """
    Dựng cấu trúc JSON cho trang sơ đồ bãi container:
    {
      "blocks": [{"code": "A", "occupied": ..., "total": 72, "rate": ..., "stacks": [...]}],
      "totals": {"occupied": ..., "total": 288, "free": ..., "rate": ...},
      "highlight": "A-01-01-02" | None
    }
    """
    if slots is None:
        slots = list(YardSlot.objects.all())
    else:
        slots = list(slots)

    slot_by_code = {s.slot_code.upper(): s for s in slots}

    normalized_highlight = None
    if highlight:
        candidate = str(highlight).strip().upper()
        if candidate in slot_by_code:
            normalized_highlight = candidate

    blocks_data = []
    total_occupied = 0
    total_slots = 0

    for block in BLOCKS:
        block_occupied = 0
        block_total = 0
        stacks = []
        for bay in BAYS:
            for row in ROWS:
                tiers = []
                height = 0
                for tier in TIERS:
                    code = f"{block}-{bay:02d}-{row:02d}-{tier:02d}"
                    slot_obj = slot_by_code.get(code)
                    is_occ = bool(slot_obj and slot_obj.is_occupied)
                    container = slot_obj.container_no if is_occ else None
                    if slot_obj is not None:
                        block_total += 1
                    if is_occ:
                        height += 1
                        block_occupied += 1
                    tiers.append({
                        'tier': tier,
                        'slot': code,
                        'container': container,
                    })
                stacks.append({
                    'code': f"{block}-{bay:02d}-{row:02d}",
                    'bay': bay,
                    'row': row,
                    'height': height,
                    'tiers': tiers,
                })

        block_rate = round((block_occupied / block_total) * 100, 1) if block_total > 0 else 0.0
        blocks_data.append({
            'code': block,
            'occupied': block_occupied,
            'total': block_total,
            'rate': block_rate,
            'stacks': stacks,
        })
        total_occupied += block_occupied
        total_slots += block_total

    overall_rate = round((total_occupied / total_slots) * 100, 1) if total_slots > 0 else 0.0

    return {
        'blocks': blocks_data,
        'totals': {
            'occupied': total_occupied,
            'total': total_slots,
            'free': max(total_slots - total_occupied, 0),
            'rate': overall_rate,
        },
        'highlight': normalized_highlight,
    }
