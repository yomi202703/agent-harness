# dispatch 直後から「no heartbeat in ~10 min」警告が出る(vendor 由来・cosmetic)

## 症状
DAG 実走で、dispatch の2秒後から毎 tick「Warning: worker w1 ... has not sent a heartbeat in ~10 min」。
実際には worker は working 中で、hook heartbeat が届き始めると警告は止む。

## 原因(vendor = orca 本体のバグを継承)
OrchestrationDb.getStaleDispatches は dispatched_at < thresholdIso を文字列比較する。
dispatched_at は SQLite の datetime('now')(`YYYY-MM-DD HH:MM:SS`)、threshold は JS の
toISOString()(`YYYY-MM-DDTHH:MM:SS.sssZ`)── 11文字目が ' '(0x20) vs 'T'(0x54) なので
どんな新しい dispatch も常に threshold より「古い」と判定される。last_heartbeat_at が
NULL の間(最初の hook 到着まで)は OR 条件が真になり毎 tick 警告。

## 扱い
- 実害なし(log のみ・auto-fail しない設計)。vendor 改変しない原則に従い修正しない。
- 初回 hook(PostToolUse ≒ 数秒)で last_heartbeat_at(ISO)が入ると比較が正しくなり止む。
- orca 上流に存在するバグ(db.ts の getStaleDispatches)── いつか上流 PR の種。

## 教訓
時刻の文字列比較は形式が1つの時だけ成立する。datetime('now') と toISOString() の混在は
「ISO-8601 compares lexicographically」の前提を静かに破る。
