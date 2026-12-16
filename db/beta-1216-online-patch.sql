-- =============================================================
-- 12/16 beta 补丁：线上库补 10 个二级类目 + 补齐缺成色的商品
-- 用法：在线上库执行一次，幂等，可重复跑
-- 说明：
--   1. 10 个二级类目与 main 分支 db/seed.sql 的 10-19 完全一致
--      （生活 5 / 运动 4 / 其他 1）
--   2. 成色补全覆盖「所有缺 condition 的商品」：
--      seed.sql 里实际是 5 条教材（1002/1003/1010/1011/1017），
--      线上库若有额外缺成色的行，这条也会一并补上
--   3. 只补缺，不覆盖已有成色：WHERE JSON_EXTRACT(attributes,'$.condition') IS NULL
-- =============================================================

-- -------------------------------------------------------------
-- 一、补 10 个二级类目（幂等：已存在则跳过）
-- -------------------------------------------------------------
INSERT IGNORE INTO category (id, name, parent_id, sort_no) VALUES
  (10, '宿舍电器', 3, 31),
  (11, '灯具',     3, 32),
  (12, '收纳家具', 3, 33),
  (13, '厨具',     3, 34),
  (14, '个护',     3, 35),
  (15, '健身器材', 4, 41),
  (16, '球类',     4, 42),
  (17, '骑行',     4, 43),
  (18, '户外',     4, 44),
  (19, '其他闲置', 5, 51);

-- -------------------------------------------------------------
-- 二、补成色（按类目给默认值：教材/其他 八成新，数码 九成新，生活/运动 七成新）
-- -------------------------------------------------------------
UPDATE product
   SET attributes = JSON_SET(
         COALESCE(attributes, JSON_OBJECT()),
         '$.condition',
         CASE category_id
           WHEN 1 THEN '九成新'
           WHEN 2 THEN '八成新'
           WHEN 3 THEN '七成新'
           WHEN 4 THEN '七成新'
           ELSE '八成新'
         END
       )
 WHERE JSON_EXTRACT(attributes, '$.condition') IS NULL
   AND status IN ('on_sale', 'sold', 'reserved', 'draft');

-- 自检
-- SELECT COUNT(*) AS total,
--        COUNT(JSON_UNQUOTE(JSON_EXTRACT(attributes, '$.condition'))) AS with_condition
--   FROM product;
