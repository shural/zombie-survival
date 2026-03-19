# 注册新物品 / 配件 / 武器指南

> 本文档描述在 **Zombie Survival Game** 中添加新物品的完整流程，供后续 AI 或开发者参考。

---

## 配置文件总览

```
shared/config/
  items.json        ← 所有 ItemType 的通用属性（名称、图标、精灵图、item_type 分类）
  attachments.json  ← 配件（attachment）的专属属性：attachment_category + 效果（spread 等）
  weapons.json      ← 武器（weapon）的弹道/射速/伤害等参数
  mods.json         ← 每把武器的改枪槽位定义（slot accepts 引用 attachment_category）
```

### 数据职责边界

| 文件 | 存什么 | 不存什么 |
|---|---|---|
| `items.json` | 名称、颜色、标签、精灵图、`item_type` 分类 | 配件类别、武器弹道 |
| `attachments.json` | `attachment_category`、配件效果（spread 等） | 物品通用属性 |
| `weapons.json` | 弹道/射速/伤害/装弹统计 | 物品通用属性 |
| `mods.json` | 槽位位置、接受的 `attachment_category` 列表 | 配件效果 |

---

## 关键概念：attachment_category

`mods.json` 中槽位的 `accepts` 字段引用的是 **attachment_category**，而非具体的 ItemType 值。

```json
// attachments.json
"gunstock":  { "attachment_category": "stock",  "spread": 0.70 }
"scope":     { "attachment_category": "scope",  "spread": 1.0  }
"flashlight":{ "attachment_category": "light",  "spread": 1.0  }

// mods.json 槽位
{ "id": "stock", "accepts": ["stock"], ... }   ← 引用 category，不是 ItemType 值
```

**好处**：同一个 `stock` 槽可以接受任何 category 为 `"stock"` 的配件（如以后加"折叠枪托"），
不需要修改 `mods.json`。

---

## 1. 注册 — 一般物品（general）

### Step 1 — `shared/item.py`
在 `ItemType` 枚举中添加一行：
```python
BATTERY = "battery"
```

### Step 2 — `shared/config/items.json`
```json
"battery": {
  "item_type":      "general",
  "name":           "Battery",
  "label":          "🔋",
  "color":          [80, 120, 200],
  "stackable":      true,
  "description":    "Powers electronic devices.",
  "attachment_tag": null,
  "sprite_file":    "item_battery.png",
  "display_size":   24,
  "transform":      {}
}
```

### Step 3 — 精灵图
将 PNG 放入 `frontend/assets/sprites/item_battery.png`。

### Step 4（可选）— 行为逻辑
若使用时有效果，在 `frontend/inventory/item_behavior.py` 的 `_ITEM_HANDLERS` 中添加处理函数。

---

## 2. 注册 — 配件（attachment）

### Step 1 — `shared/item.py`
```python
SUPPRESSOR = "suppressor"
```

### Step 2 — `shared/config/items.json`
```json
"suppressor": {
  "item_type":      "attachment",
  "name":           "Suppressor",
  "label":          "🔇",
  "color":          [60, 60, 70],
  "stackable":      false,
  "description":    "Reduces gunshot noise.",
  "attachment_tag": "消音",
  "sprite_file":    "item_suppressor.png",
  "display_size":   36,
  "transform":      {}
}
```

### Step 3 — `shared/config/attachments.json`
```json
"suppressor": {
  "attachment_category": "muzzle",
  "spread": 1.05
}
```
> `attachment_category` 决定该配件能装进哪类槽位。

### Step 4 — `shared/config/mods.json`（或用编辑器）
在目标武器的槽位定义中，把 `"muzzle"` 加入 `accepts` 列表，或新增一个槽位：
```json
{
  "id":      "muzzle",
  "label":   "枪口",
  "accepts": ["muzzle"],
  "rel_pos": [0.5, 0.0]
}
```
> 运行 `python tools/mod_editor.py` 可用 GUI 操作。

### Step 5 — 精灵图
放入 `frontend/assets/sprites/item_suppressor.png`。

---

## 3. 注册 — 武器（weapon）

### Step 1 — `shared/item.py`
```python
SHOTGUN = "shotgun"
```

### Step 2 — `shared/config/items.json`
```json
"shotgun": {
  "item_type":      "weapon",
  "name":           "Pump-Action Shotgun",
  "label":          "🔫",
  "color":          [100, 80, 60],
  "stackable":      false,
  "description":    "12 gauge. Devastating at close range.",
  "attachment_tag": null,
  "sprite_file":    "item_shotgun.png",
  "display_size":   72,
  "transform":      {}
}
```

### Step 3 — `shared/config/weapons.json`
```json
"shotgun": {
  "item_type": "shotgun",
  "stats": {
    "crit_chance": 0.4, "crit_damage": 60,
    "mag_size": 8, "fire_delay": 0.1, "cycle_delay": 0.7,
    "max_range": 400, "muzzle_flash_dur": 0.08,
    "bullet_speed": 7000, "muzzle_offset": 30,
    "full_auto": false, "random_spread": 0.18,
    "reload_time": 0.8, "reload_mode": "single"
  },
  "pattern": [0.0]
}
```

### Step 4 — `mods.json` 自动同步
`shared/mod_config.py` 在 import 时会自动将 `weapons.json` 中新武器以空槽列表写入 `mods.json`。
新武器即刻出现在改枪台和编辑器的枪支列表中。

### Step 5 — 精灵图
放入 `frontend/assets/sprites/item_shotgun.png`。

### Step 6（可选）— 武器系统逻辑
特殊射击行为（如散弹多弹丸）在 `frontend/entities/weapon_system.py` 中扩展。

---

## 改枪槽位编辑器

```bash
source .venv/bin/activate && python tools/mod_editor.py
```

| 操作 | 说明 |
|---|---|
| 左键拖动插槽 | 调整 `rel_pos` |
| 右键点击插槽 | 删除槽位 |
| 右侧面板 | 编辑 id / 标签 / accepts（填 category 字符串） |
| Ctrl+S | 保存到 `mods.json` |
| Ctrl+Z | 撤销 |

---

## 数据流速查

```
ItemType 枚举 (item.py)
  └─ items.json          → 名称/颜色/图标/item_type 分类
       ├─ item_type = "general"     → 无附加配置
       ├─ item_type = "weapon"      → weapons.json（弹道参数）
       └─ item_type = "attachment"  → attachments.json
                                         ├─ attachment_category  ← slot accepts 引用此值
                                         └─ 效果加成（spread 等）

mods.json（改枪槽位）
  └─ slot.accepts = [attachment_category, ...]  ← 不是 ItemType 值！
  └─ 自动从 weapons.json 同步缺失武器
```
