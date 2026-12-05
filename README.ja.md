# constraint-lint

**プロンプトや仕様書を要約・圧縮・改訂した際に、重要な制約条件が意図せず抜け落ちていないかを静的にチェックする CLI & GitHub Action ツールです。**

[English README](README.md)

## 特徴

- **完全オフライン・ゼロ依存**: Python 3.10+ の標準ライブラリのみで動作。LLM API キー不要、高速・決定論的。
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

# GitHub PRコメント・Step Summary向けのMarkdown出力
constraint-lint examples/original_prompt.md examples/compressed_prompt.md --format markdown

# JSON出力
constraint-lint examples/original_prompt.md examples/compressed_prompt.md --format json
```

インストールせずに直接実行することも可能です：

```bash
PYTHONPATH=src python -m constraint_lint examples/original_prompt.md examples/compressed_prompt.md
```

## テストの実行

```bash
python -m unittest discover -s tests -v
```

## ライセンス

[MIT License](LICENSE)
