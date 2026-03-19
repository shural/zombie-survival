# 城市生成系统 — 实现方案（街道优先，任意角度）

城市生成以**街道网络为骨架**，街道可任意角度延伸，建筑填充街道两侧的街区。

---

## 整体流程

```
① CityGenerator 生长街道图（节点 + 任意角度的边）
         ↓
② 每条 road 两侧自动生成平行 sidewalk
         ↓
③ 街道两侧 buffer 区域内填充建筑（调用现有 BuildingGenerator）
         ↓
④ WorldRenderer: draw_streets (Layer 1) → draw_floors (1.5) → draw_obstacles (2.5)
```

---

## 提议改动

### 1. Street 对象

#### [NEW] [street.py](file:///Users/xiong/zombieSurvivalGame/frontend/entities/street.py)

街道是一条**有宽度的线段（任意角度）**。渲染时与 Building 墙体相同方式计算 4 角多边形，**不参与碰撞**。

```python
class Street:
    """A road segment at any angle — visual only, no collision."""
    def __init__(self, x1, y1, x2, y2, width=44, street_type='road'):
        self.x1, self.y1 = x1, y1
        self.x2, self.y2 = x2, y2
        self.width       = width       # 行车道总宽（像素）
        self.street_type = street_type # 'road' | 'sidewalk' | 'alley'
        self._bbox       = _compute_bbox(x1, y1, x2, y2, width)

    def get_bounding_rect(self): return self._bbox
```

`Street` **不继承 [Obstacle](file:///Users/xiong/zombieSurvivalGame/frontend/entities/obstacle.py#12-22)**，不进碰撞/光照系统。

---

### 2. 城市生成器

#### [NEW] [city_generator.py](file:///Users/xiong/zombieSurvivalGame/frontend/world/city_generator.py)

**街道生长算法：**

1. 随机选 1–3 个城市种子点（距安全区外）
2. 从种子出发，维护"待扩展节点"队列
3. 每步以 **基准角度 ± 偏转（±15°）** 延伸新段（长 150–400px）
4. 70% 概率同向延续，20% 概率分叉（角度 ±70°–110°，模拟 T/十字路口）
5. 到达上限（~80 条 road）停止
6. 每条 road 两侧各偏移 `road_width/2 + 8px` 自动生成平行 sidewalk（宽 16px）

**建筑填充：** 在每条 road 两侧 `sidewalk_width + building_margin` 距离处，沿街道方向每隔 220px 尝试放置一栋建筑（调用 `BuildingGenerator._place()`，强制跳过 spawn_chance roll，保留反重叠检测）。

**接口：**

```python
class CityGenerator:
    def generate(self, rng, world_center, safe_zone_radius
                 ) -> tuple[list[Street], list[Building]]:
        ...
```

---

### 3. 渲染层

#### [MODIFY] [world_renderer.py](file:///Users/xiong/zombieSurvivalGame/frontend/render/world_renderer.py)

新增 `draw_streets(streets, ctx)` — 在 [draw_floors](file:///Users/xiong/zombieSurvivalGame/frontend/render/world_renderer.py#37-50) 之前调用：

| 类型 | 底色 | 纹理细节 |
|---|---|---|
| `road` | [(42, 42, 46)](file:///Users/xiong/zombieSurvivalGame/frontend/entities/obstacle.py#126-151) 沥青深灰 | 白色虚线中线（24px 段，16px 间隔） |
| `sidewalk` | [(78, 75, 68)](file:///Users/xiong/zombieSurvivalGame/frontend/entities/obstacle.py#126-151) 水泥浅灰 | 深色缝线网格（18px 间距，1px 宽） |
| `alley` | [(35, 33, 31)](file:///Users/xiong/zombieSurvivalGame/frontend/entities/obstacle.py#126-151) 暗巷黑 | 无纹理 |

渲染：per-segment 计算 4 角多边形 → `pygame.draw.polygon()`，再叠加中线/网格，全部支持任意角度。

---

### 4. World 集成

#### [MODIFY] [world.py](file:///Users/xiong/zombieSurvivalGame/frontend/world/world.py)

- 新增 `self.streets: list = []`
- [generate()](file:///Users/xiong/zombieSurvivalGame/frontend/world/world.py#49-101) 末尾调用 `CityGenerator().generate(...)` → 街道追加到 `self.streets`，建筑追加到 `self.obstacles`
- 新增 `draw_streets(ctx)` 代理

---

### 调用顺序

```
Layer 1.0  →  world.draw_streets()     ← 【新增】沥青/人行道
Layer 1.5  →  world.draw_floors()      ← 建筑室内地板（不变）
Layer 2.5  →  world.draw_obstacles()   ← 建筑墙体（不变）
```

---

## 验证方案

### 冒烟脚本（无窗口）

```bash
cd /Users/xiong/zombieSurvivalGame && source .venv/bin/activate
python -c "
import os; os.environ['SDL_VIDEODRIVER']='dummy'
import pygame; pygame.init()
from frontend.world.city_generator import CityGenerator
import random
streets, buildings = CityGenerator().generate(random.Random(42), 4000, 200)
print(f'街道: {len(streets)}  建筑: {len(buildings)}')
assert len(streets) > 0 and len(buildings) > 0
print('OK')
"
```

### 游戏内目测

```bash
python run_client.py
```

1. 出现任意角度街道（非全横平竖直）
2. road 显示沥青色 + 白色虚线中线
3. sidewalk 显示水泥色 + 缝线网格
4. 街道两侧紧邻建筑群
5. 玩家/僵尸可在街道正常行走（无碰撞）


---

## 提议改动

### 1. Street 对象

#### [NEW] [street.py](file:///Users/xiong/zombieSurvivalGame/frontend/entities/street.py)

`Street` 是一个**纯视觉地面图层**，不参与碰撞，不阻挡寻路。  
数据极简：一个世界坐标矩形 + 一个 `street_type` 字符串（用于查找样式）。

```python
class Street:
    def __init__(self, x, y, width, height, street_type='road'):
        self.rect         = pygame.Rect(x, y, width, height)
        self.street_type  = street_type   # 'road' | 'sidewalk' | 'alley'

    def get_bounding_rect(self): return self.rect
```

`Street` **故意不继承 [Obstacle](file:///Users/xiong/zombieSurvivalGame/frontend/entities/obstacle.py#12-22)**，不提供 [get_colliders()](file:///Users/xiong/zombieSurvivalGame/frontend/entities/obstacle.py#15-18)，避免进入碰撞系统。

---

### 2. 城区与街道生成器

#### [NEW] [city_generator.py](file:///Users/xiong/zombieSurvivalGame/frontend/world/city_generator.py)

负责：
- 选定城区块坐标（`city_chunks: set`）
- 每个城市 chunk 生成一条 **横向道路矩形** + 一条 **纵向道路矩形**（像素宽度 = `STREET_WIDTH = 40px`，贴着 chunk 四边）
- 对城市 chunk 调用 `BuildingGenerator.generate_chunk()` 但**强制偏移建筑原点**，给街道留出边距

```
chunk（400×400px）布局示意：
┌────────────────────────────────┐
│ ← 40px → │  building area  │  │
│  (street) │                 │  │
│           │                 │  │
│           └─────────────────┘  │
│         ↑ 40px (bottom street) │
└────────────────────────────────┘
```

---

### 3. 渲染层扩展

#### [MODIFY] [world_renderer.py](file:///Users/xiong/zombieSurvivalGame/frontend/render/world_renderer.py)

新增 `draw_streets(streets, ctx)` 公共方法，在 [draw_floors](file:///Users/xiong/zombieSurvivalGame/frontend/render/world_renderer.py#37-50) 之前调用（Layer 1）：

| 街道类型 | 底色 | 细节 |
|---|---|---|
| `road` | [(45, 45, 48)](file:///Users/xiong/zombieSurvivalGame/frontend/entities/obstacle.py#126-151) 深沥青灰 | 虚线中线（白色，每 30px 一段） |
| `sidewalk` | [(80, 78, 72)](file:///Users/xiong/zombieSurvivalGame/frontend/entities/obstacle.py#126-151) 浅水泥色 | 网格线（深色，间距 20px） |
| `alley` | [(38, 36, 34)](file:///Users/xiong/zombieSurvivalGame/frontend/entities/obstacle.py#126-151) 暗巷色 | 无装饰 |

---

### 4. World 集成

#### [MODIFY] [world.py](file:///Users/xiong/zombieSurvivalGame/frontend/world/world.py)

- 新增 `self.streets: list[Street] = []`
- [generate()](file:///Users/xiong/zombieSurvivalGame/frontend/world/world.py#49-101) 里创建 `CityGenerator` 实例，调用 `plan_city()` 获取 `city_chunks`，遍历 chunk 时若命中则同时生成街道并压入 `self.streets`
- 新增 `draw_streets(ctx)` 代理方法

---

### 主调用顺序（现有渲染顺序不变，插入新层）

```
Layer 1.0  →  world.draw_streets()     ← 【新增】沥青地面
Layer 1.5  →  world.draw_floors()      ← 建筑室内地板（不变）
Layer 2.5  →  world.draw_obstacles()   ← 建筑墙体 / 岩石（不变）
```

---

## 验证方案

### 运行游戏直接目测

```bash
cd /Users/xiong/zombieSurvivalGame
source .venv/bin/activate
python run_client.py
```

检查点：
1. 世界中出现若干密集建筑区域（城区），周围有明显深灰沥青地面
2. 城区建筑之间的间隙显示街道材质，而非旷野背景色
3. 旷野区块仍为原有背景色，无多余绘制
4. 进入城区行走，玩家和僵尸可以正常在街道上通行（无碰撞障碍）
5. 建筑地板（室内砖格）仍正确绘制于街道之上

### 快速冒烟脚本（不需要 pygame 窗口）

```bash
cd /Users/xiong/zombieSurvivalGame
source .venv/bin/activate
python -c "
from frontend.world.city_generator import CityGenerator
import random
rng = random.Random(42)
cg = CityGenerator()
chunks, streets = cg.plan_city(rng, world_size=8000, chunk_size=400)
print('城区 chunk 数:', len(chunks))
print('街道对象数:', len(streets))
assert len(streets) >= len(chunks) * 2, '每个城市 chunk 应至少有 2 条街道'
print('OK')
"
```
