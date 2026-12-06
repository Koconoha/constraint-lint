# constraint-lint

**プロンプトや仕様書を要約・圧縮・改訂した際に、重要な制約条件が意図せず抜け落ちていないかを静的にチェックする CLI & GitHub Action ツールです。**

[English README](README.md)

## 特徴と適用範囲

- **構造化プロンプト特化（`AGENTS.md` / `CLAUDE.md` / 仕様書向け）**: 箇条書き限定（`--bullets-only`）・セクション限定（`--sections "Rules,Safety"`）・明示ロック（`<!-- must-keep -->`）により散文ノイズを抑え、高い信頼度でチェックできます。
- **完全オフライン・ゼロ依存**: Python 3.11+ の標準ライブラリのみで動作。LLM API キー不要、高速・決定論的。
- **検出カテゴリ**:
  1. **技術識別子 (`identifier`)**: バッククォート内のフラグ・環境変数・パス（`` `--dry-run` ``, `` `API_KEY` ``, `` `src/config.py` `` 等）
  2. **明示ロック (`locked`)**: `<!-- must-keep -->` または `<!-- constraint-lint:lock -->` を付けた行
  3. **数値・境界値 (`boundary`)**: `>= 2`, `under 500 characters`, `1 minute` ↔ `60s`, `三つまで`, `500文字以内` など
  4. **否定・禁止 (`negation`)**: `never`, `do not`, `must not`, `禁止`, `しないこと`, `やめて` など
  5. **例外・条件 (`exception`)**: `unless`, `except`, `only if`, `ただし`, `を除く`, `場合に限り` など
  6. **必須・義務 (`obligation`)**: `must`, `always`, `required`, `必須`, `必ず`, `〜てください` など
  7. **独自ルール (`custom`)**: `.constraint-lint.toml` の `[[custom_patterns]]` で定義した正規表現
- **Non-goals（対象外）**: 長文散文の自由な意味言い換え判定は対象外です（純粋な字面比較の限界を超えるため、`--bullets-only` や `--sections` で構造化ルールに絞って使う設計です）。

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
