# What broke

## 1. ml/data was silently ignored by git (2026-10-20)

**What I saw:** The commit listed 7 files when I expected 8, and git status said "clean".

**Cause:** I wrote data/ in .gitignore instead of /data/. Without the leading slash, git ignores every directory named as data at any depth.

**Fix:** I changed data/ to /data/. The leading slash now ensures that only the top level directory gets ignored. 

**How I'll notice sooner:** Always check git ls-files for the file names that you are expecting to be tracked.