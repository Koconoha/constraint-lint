# constraint-lint

**プロンプトや仕様書を要約・圧縮・改訂した際に、重要な制約条件が意図せず抜け落ちていないかを静的にチェックする CLI & GitHub Action ツールです。**

[English README](README.md)

## 特徴

- **完全オフライン・ゼロ依存**: Python 3.11+ の標準ライブラリのみで動作。LLM API キー不要、高速・決定論的。
- **4大カテゴリの制約を検出**:
  1. **否定・禁止 (`negation`)**: `never`, `do not`, `must not`, `禁止`, `しないこと`, `してはならない` など
  2. **数値・境界値 (`boundary`)**: `>= 2`, `under 500 characters`, `within 30 seconds`, `3回以上`, `500文字以内` など
  3. **例外・条件 (`exception`)**: `unless`, `except`, `only if`, `ただし`, `を除く`, `場合に限り` など
  4. **必須・義務 (`obligation`)**: `must`, `always`, `required`, `必須`, `必ず`, `常に` など
- **人間レビュー支援に特化（レポート専用）**: ファイルの自動改変は行わず、デフォルトでは終了コード `0` で警告レポートのみを出力します（CIで失敗させたい場合のみ `--fail-on-warn` を指定）。
- **英語・日本語の両対応**: 英語プロンプト・日本語プロンプト・混在ドキュメントのいずれでも利用できます。

## インストールと実行

```bash
# ローカルインストール
pip install -e .

# 英語サンプルでの実行
constraint-lint examples/original_prompt.md examples/compressed_prompt.md

# 日本語サンプルでの実行
constraint-lint examples/original_prompt_ja.md examples/compressed_prompt_ja.md

# Git ベース比較（PR で編集したファイルを main と直接比較・複数ファイル/glob 対応）
constraint-lint --base origin/main "prompts/*.md" --format markdown

# GitHub PRコメント・Step Summary向けのMarkdown出力
constraint-lint examples/original_prompt.md examples/compressed_prompt.md --format markdown

# JSON出力
constraint-lint examples/original_prompt.md examples/compressed_prompt.md --format json
```

### 設定ファイル（`.constraint-lint.toml`）

Python 3.11 標準の `tomllib` を利用し、ゼロ依存のまま `.constraint-lint.toml`（または `pyproject.toml` の `[tool.constraint-lint]`）で無視パターンや独自必須ルールを定義できます：

```toml
ignore_patterns = ["example placeholder", "^Note:"]

[[custom_patterns]]
name = "compliance"
pattern = "GDPR|SOC2|PII"
```

インストールせずに直接実行することも可能です：

```bash
PYTHONPATH=src python -m constraint_lint examples/original_prompt.md examples/compressed_prompt.md
```

## テストの実行

```bash
python -m unittest discover -s tests -v
```

## 今後の予定（Roadmap）

本体の「完全オフライン・ゼロ依存」という前提を維持したまま、以下を予定しています：

- ルールベースのさらなる精度改善（複文・複数文またぎ照合、英日表現の拡充）
- 純粋な字面ルールでは拾いにくい言い換え向けに、任意の軽量オフライン意味判定オプション（蒸留済み小型 NLI モデル等）の検討（※デフォルトは引き続きゼロ依存）

## ライセンス

[MIT License](LICENSE)
