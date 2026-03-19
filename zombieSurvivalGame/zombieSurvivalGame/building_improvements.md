# 待办任务

## 1. 墙体交界处优化

**问题**：两段墙相接时端部重叠、出现锯齿或缝隙，视觉上不自然。

**思路**：
- 检测同一建筑内端点重合的墙段对（欧氏距离 < 阈值）
- 在渲染时把相交处做 **miter join**（斜切）或 **bevel join**，裁掉重叠三角形
- 或在 `_draw_building_walls` 里对共顶点的多段墙做凸包合并，统一绘制轮廓

**相关文件**：`frontend/render/world_renderer.py` → `_draw_building_walls`

---

## 2. 路口生成

**问题**：道路在交叉点没有渲染路口，两条路的人行道/路面直接叠压，缺少路口地面。

**思路**：
- 在 `StreetGraph` 或路网后处理阶段检测所有 T/十字/Y 路口节点
- 对每个路口节点，计算所有相交道路的宽度，生成路口填充多边形（convex hull 或简单矩形）
- 在 `draw_streets` 前单独绘制路口地面层（同路面颜色，无人行道线）

**相关文件**：`frontend/world/city_generator.py`、`frontend/render/world_renderer.py` → `draw_streets`

---

## 3. 城市生成逻辑优化

当前已知问题 / 改进方向：
- **道路网络**：分支密度与人口密度挂钩，但边缘区道路仍然过密
- **城市形态**：椭圆边界 + 噪声的边缘建筑密度衰减可以更平滑
- **建筑朝向**：大多数建筑应沿最近道路方向对齐
- **区块划分**：可引入简单的 zone（住宅/商业/工业）分类，驱动建筑类型选择

**相关文件**：`frontend/world/city_generator.py`、`frontend/world/population_density.py`、`frontend/world/building_generator.py`

---

## 5. 物品系统扩展（Interactable Items）

**目标**：让建筑室内散落可交互物品（药品、弹药箱、武器残骸等），玩家可拾取/检查。

**思路**：
- 在建筑 JSON 里新增 `loot_spawns` 字段，标注可能出现物品的局部坐标（相对 bounding_box 原点）
- 游戏加载建筑时，按 `loot_table`（权重列表）随机选择生成哪些物品
- `PickupItem` 复用现有拾取系统；需要支持"容器"概念（打开储物柜才能拾取）

**扩展点**：
- 容器类物品（抽屉、保险箱）：需要碰撞/交互检测 + 动画（开盖/开门）
- 按建筑类型配置不同 loot table（医院 → 医疗品多；仓库 → 弹药多）

**相关文件**：`shared/building_type.py`、`shared/item.py`、`frontend/entities/pickup_item.py`、`frontend/world/building_generator.py`

---

## 6. 可推动物体（Pushable Physics Objects）

**目标**：建筑室内的桌椅、货箱等可被玩家/车辆推动，提供掩体动态性。

**思路**：

1. **数据层**
   - 在建筑 JSON 里新增 `furniture` 数组，每个元素包含：类型、局部坐标、质量（`mass`）、是否可推
   - 新建 `Furniture` 实体类，继承/组合 `Building` 的碰撞逻辑

2. **物理层**（轻量，无需完整物理引擎）
   - 玩家/车辆碰撞时：计算推力向量 = 接触法向量 × 冲量（速度×质量比）
   - 每帧对速度做摩擦衰减（velocity *= 0.85）
   - 碰墙后速度清零（AABB sweep 检测）

3. **渲染层**
   - 家具有独立 `world_pos`（可动），复用现有建筑渲染管线
   - 阴影/遮罩随位置动态更新

**注意**：僵尸 AI 寻路（NavGrid）需要动态感知推动后的障碍物位置变化，可选方案是局部脏区重建。

**相关文件**：新建 `frontend/entities/furniture.py`；`frontend/collision/collider.py`；`frontend/world/world.py`（chunk 注入）

---

## 7. 可破坏物体（Destructible Objects / 内饰）

**目标**：玩家/僵尸/爆炸可破坏门、窗户、薄墙、家具，提高战术深度。

**思路**：

1. **耐久度模型**
   - `WallDef` 新增 `hp: int`（默认 None = 无敌）和 `material`（`wood`/`glass`/`concrete`）
   - 不同武器对不同材质造成不同穿透伤害（glass 一击即碎，concrete 几乎无法破坏）

2. **破坏效果**
   - 血量归零时将该 wall segment 从 `wall_segments` 列表移除（同时更新碰撞/光线遮挡）
   - 播放碎裂粒子动画（玻璃碎片/木屑），可复用 `BloodDecalManager` 的 decal 贴图机制
   - 可选：破坏后留下残骸 sprite（半透明碎片）

3. **门的特殊处理**
   - 门默认"关闭"状态 = 一段有 hp 的 wall segment
   - 受到足够伤害 → 移除该段 → 门洞打开（已有 `_apply_doors` 基础可复用）
   - 或支持"踹门"交互：按 E 键 + 近距离检测

4. **寻路影响**
   - 破坏后更新局部 NavGrid（仅针对被破坏 wall 所在 chunk）

**相关文件**：`shared/building_type.py`（`WallDef`）、`frontend/entities/obstacle.py`（`Building`）、`frontend/render/world_renderer.py`、`frontend/collision/collider.py`


---

## 4. 建筑平面图自动转换（Floor Plan → JSON）

**目标**：导入消防疏散图、建筑设计图等平面图图片，自动识别墙体并输出建筑 JSON，大幅减少手动编辑工作量。

**思路**：

1. **图像预处理**
   - 灰度化 + 自适应阈值二值化（`cv2.adaptiveThreshold`）
   - 去噪（形态学开运算）、边缘增强

2. **直线检测 → 墙段**
   - 用 **霍夫变换**（`cv2.HoughLinesP`）检测墙体直线段
   - 合并近似共线的短线段（端点距离 + 角度阈值）
   - 像素坐标 → 世界坐标（按用户指定比例尺换算）

3. **拓扑清理**
   - T/L 接头的端点对齐（snap to grid or nearest endpoint）
   - 去除过短杂线、孤立线段

4. **输出 JSON**
   - 按现有 `WallDef` schema 生成 `walls` 数组
   - 自动估算 `bounding_box`、`wall_thickness`
   - 写入 `shared/config/buildings/<id>.json`

**可选增强**：
- 接入 LLM / Vision API（如 GPT-4o）用于识别房间标注、门窗位置
- 导入后在建筑编辑器里弹出预览，支持手动微调再保存

**依赖**：`opencv-python`（`cv2`）、`numpy`

**相关文件**：新建 `tools/floorplan_importer.py`，建筑编辑器可加入「Import Floor Plan」菜单项

---

## 8. 城市建筑密度与类型优化

### 8.1 城市建筑池分离（City Building Pool）

**问题**：`BUILDING_POOL` 把野外小建筑（`cabin` 7.7m、`bunker` 7.2m）和城市大建筑混用，城市区生成时随机选到这些建筑，视觉上荒谬。

**方案**：
- 在 `shared/building_type.py` 给每个 `BuildingType` 增加 `tags: set[str]` 字段（如 `{"urban"}` / `{"rural"}`）
- 导出专用城市建筑池：`CITY_BUILDING_POOL = [b for b in BUILDING_POOL if 'urban' in b.tags]`
- `city_generator.py` 的 `_place_building_at` 使用 `CITY_BUILDING_POOL`，`building_generator.py` 的野外路径保持用完整 `BUILDING_POOL`

**城市建筑目标尺寸参考（36px = 1m）**：

| 类型 | 宽 × 深 (m) | 宽 × 深 (px) |
|---|---|---|
| 路边小商铺 | 10×20 | 360×720 |
| 普通公寓楼 | 20×30 | 720×1080 |
| 中型办公楼 | 25×35 | 900×1260 |
| 大型商场 | 40×60 | 1440×2160 |

**相关文件**：`shared/building_type.py`、`frontend/world/city_generator.py`

---

### 8.2 城市建筑密度参数调整

**问题**：当前参数（按 preview ×27 缩放）导致路边建筑间距过大（2160px ≈ 60m），实际城市街道两侧应每隔 20–30m 就有建筑。

**建议参数调整**（在 `city_generator.py` 顶部常量）：

```python
# 路边建筑（当前 → 建议）
BLD_INTERVAL  = 2160  →  800    # 路边建筑间距：60m → 22m
BLD_SIDE_DIST = 1026  →  650    # 建筑离路中心偏移：28m → 18m
BLD_ROAD_GAP  = 216   →  100    # 建筑边缘离路最小距离
BLD_BLD_GAP   = 54    →  20     # 建筑相互最小间距
BLD_HALF_W    = 540   →  280    # 碰撞判断圆半轴（不影响真实建筑尺寸）
BLD_HALF_H    = 297   →  160

# 填充建筑（当前 → 建议）
FILL_STEP_R   = 1755  →  900    # 极坐标网格径向步距：49m → 25m
FILL_STEP_TH  = 0.09  →  0.14   # 角向步距（更密）
FILL_ROAD_GAP = 432   →  200    # 与道路最小距离
FILL_HALF_W   = 486   →  250
FILL_HALF_H   = 297   →  160
```

**相关文件**：`frontend/world/city_generator.py`（顶部常量块）

---

### 8.3 道路宽度校准

**问题**：当前道路宽度偏窄（AVENUE_W=432px=12m、ROAD_W=180px=5m），真实城市主干道宽 30–40m，次干道宽 15–20m。

**建议**：

```python
AVENUE_W = 1080   # 主干道 30m（原 12m）
ROAD_W   = 540    # 次干道 15m（原 5m）
ALLEY_W  = 216    # 小路   6m（原 3m）
_SW_W    = 108    # 人行道 3m（原 1.3m）
```

同步调整建筑偏移 `BLD_SIDE_DIST`，确保路边建筑刚好贴近加宽后的人行道外沿。

**相关文件**：`frontend/world/city_generator.py`（Road width 常量块）

