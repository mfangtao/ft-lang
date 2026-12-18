# 将 FT 推送到 GitHub

本地已就绪：

- Git 仓库：`F:\项目\自创编程语言`（分支 `main`）
- 首个提交：`FT 1.4.0: ecosystem-grade language toolchain`
- `.gitignore` 已排除 node_modules / 临时文件 / 构建产物

本机**没有** `gh` CLI，也未检测到 `GITHUB_TOKEN`，因此**远程仓库需要你在 GitHub 上创建**（约 1 分钟）。

## 方式 A：网页创建（推荐）

1. 打开 https://github.com/new  
2. Repository name：`ft-lang`（可自定）  
3. 选 **Private** 或 Public  
4. **不要**勾选 Initialize with README  
5. Create repository  

然后在本目录执行（把 `你的用户名` 换成 GitHub 用户名）：

```powershell
cd F:\项目\自创编程语言
git remote add origin https://github.com/你的用户名/ft-lang.git
git branch -M main
git push -u origin main
```

若要求登录：浏览器会弹出 GitHub 凭据，或使用 Personal Access Token（repo 权限）。

## 方式 B：GitHub CLI（可选）

```powershell
winget install --id GitHub.cli
gh auth login
gh repo create ft-lang --private --source . --push
```

## 推送前可再确认

```powershell
git status
git log --oneline -3
```

首次 push 后仓库地址形如：`https://github.com/你的用户名/ft-lang`
