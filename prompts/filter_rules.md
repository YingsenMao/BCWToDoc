# Internal Change Filter Rules

## Purpose
Filter out commits that do not affect user-visible behavior. These should NOT trigger PRD updates.

## Filter Patterns (case-insensitive)
1. **Commit Types**:
   - `chore:` - Maintenance tasks
   - `refactor:` - Code restructuring without behavior change
   - `style:` - Formatting, whitespace, linting
   - `test:` - Test additions/changes
   - `docs:` - Documentation updates (unless PRD itself)

2. **Keywords in Commit Message**:
   - 日志 (logs)
   - mock
   - 测试 (test)
   - 环境配置 (env config)
   - SQL 整理 (SQL tidying)
   - 重构 (refactor)

3. **File Patterns** (spot-check before filtering):
   - Pure log level changes
   - Mock/test interfaces
   - Environment configuration files
   - SQL script tidying (not schema changes)
   - Internal documentation

## Verification
Before filtering, spot-check 1-2 commits' diffs to ensure they are truly internal. Do not rely solely on commit messages.

## Output
- Return list of internal clusters with justification.
- Mark as "内部变更，PRD 无需更新" (internal change, no PRD update needed).
