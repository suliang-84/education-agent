-- 错题本：学生 / 家长手动「标记已掌握」要在复习记录里留痕，但不能算一次复习（否则会占掉当天的复习机会），所以新增 method = manual
ALTER TABLE wb_review_logs DROP CONSTRAINT IF EXISTS wb_review_logs_method_check;
ALTER TABLE wb_review_logs ADD CONSTRAINT wb_review_logs_method_check CHECK (method IN ('review', 'practice', 'training', 'paper', 'manual'));
