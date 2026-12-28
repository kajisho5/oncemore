# 引き継ぎ（2026-12-28 23:20 JST）

oncemore 2.5.0 を作っている途中の状態。これだけ読めば、別の人や別の AI が続けられるように書いた。リポジトリの決まりは `CLAUDE.md`、決定とその理由は `docs/DECISIONS.md`。

## いまの状態

- 公開済みの最新は **2.4.0**（main は `fc964ef`）。
- **2.5.0** はブランチ `kajisho5/project-thread-xs3ll9`。機能は全部入っていて、手元のテストとCI、公開がまだ。
- **vtskit 1.1.0** は公開済み（kajisho5/vtskit#59、PyPI と GitHub のリリースの両方を確かめた）。このブランチに取り込み済み（`oncemore/_vendor/vtskit` と `rust/vendor/vtskit`）。
- **文字のエフェクト**（2.6.0 の予定）の作りかけは、ブランチ `kajisho5/project-thread-xs3ll9-effects`。

## 2.5.0 に入るもの

| 中身 | 決定の記録 | テスト |
| --- | --- | --- |
| 左右のキーで飛ばされるボタンの直し。足す・動かすと並び順でつなぎ直し、作成済みのメニューは「並び順につなぐ」で直る | §578 | `tests/test_2_row_keys_578.py` |
| 奇数の位置の画像が、ディスクで 1 ピクセルずれる不具合の直し。サムネイルと長方形の枠線 | §579 | `tests/test_2_lines_579.py` |
| 同じ種類のものを選んだとき、プロパティの見ていた位置を保つ | §580 | `tests/test_2_same_place_580.py` |
| 枠の色・文字の色・枠の太さを、選択中と非選択時で別々に。色を文字（#番号・RGB・CMYK）で貼り付け | §581 | `tests/test_2_colours_581.py` |

### 決まったこと

- 枠と文字の両方を、状態ごとに別々に決められるようにする。「枠は白のまま、選ぶと文字だけ黄色」が迷わず作れること。DVD でもできること（だから vtskit を直した）。
- CMYK で貼った色は RGB に直して保存し、元の数字は残さない（理由は §581）。印刷の色は、印刷の画面に専用の欄を作るときに CMYK のまま持つ。
- 作成済みのプロジェクトは、開いただけでは変わらない。奇数の位置の画像だけは、作り直すと 1 ピクセル動く（了承済み）。
- 設定の総当たりの確認はしない。頼まれた機能を先に出す。
- CI は、変えた所と関係のない組を待たなくてよい。テストを消す・無効にする・落ちても通す、はしない。

## 終わっていないこと（この順で）

1. `contract/contract.json` を今のエンジンで作り直したものと比べる（`tests/` の契約のテストが教える）。
2. 変えた所のテストを手元で通す（下のコマンド）。ブラウザのテストは CI か、Playwright のある所で動かす。`test_2_colours_581.TestOnThePage` はまだ一度も動かしていない。
3. 2.4.0 のエンジンと今のエンジンで、新しい項目を使わない同じプロジェクトを作り、メニューの絵とディスクが同じことを確かめる。
4. 下書きの PR を出し、CI を通し、main に入れる。
5. 公開して、配布物を確かめる。

```bash
# エンジン（速く作る設定。Cargo.toml は変えない）
cd rust && CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 CARGO_INCREMENTAL=1 cargo build --release && cd ..
export ONCEMORE_TEST_ENGINE=$PWD/rust/target/release/oncemore-core ONCEMORE_RUST_BIN=$PWD/rust/target/release/oncemore-core
python -m unittest tests.test_2_colours_581 tests.test_2_lines_579 tests.test_2_row_keys_578 tests.test_2_same_place_580 tests.test_2_frameless_577 tests.test_ci_needs
# main に入ったあとの公開（22 分くらい）
gh api -X POST repos/kajisho5/oncemore/actions/workflows/release.yml/dispatches -f ref=main -f 'inputs[tag]=v2.5.0' -f 'inputs[publish]=true'
```

公開の文は `docs/release-notes/v2.5.0.md`。公開したら、リリースが下書きでないこと、ファイルと SHA256SUMS、アプリのバージョン、公証（ジョブのログの `status: Accepted`）、Linux の `oncemore --version` を見る。

## 分かっている不具合・確かめていないこと

- 上下反転・両方反転にした文字やボタンは、置く位置によって縦に 1 ピクセルずれることがある。原因は調べていない。2.5.0 は待たせない。
- 家庭用のプレーヤーとテレビでは見ていない。DVD は libdvdnav、Blu-ray は libbluray で再生して確かめている。
- 4K と Web の新しい色は、編集画面と同じ絵の処理を使うことをコードで見ただけ。
- 設定の組み合わせを総当たりでは試していない。

## 次にやること（2.5.0 のあと）

1. **文字のエフェクト**：光、影のぼかし、グラデーション、ひと押しの見た目（なし・ネオン・影・金・銀）、ハイライトの光（Blu-ray・4K・Web だけ。DVD には付けない）。作る承認は出ている。設計は `docs/plans/effects-design.md`、見本は `effects-mock.jpg`、仕上がりは `effects-result.jpg`。
   - 作りかけのブランチは 2.4.0 の途中から分かれている。2.5.0 の main に載せ直し、DECISIONS の番号を振り直す。`highlight_glow` は `rust/src/lights.rs` と合わせる必要がある。
   - 分かっている失敗：`test_no_word_of_its_fields_is_broken`、`test_press_menus_485`（`tests/press_all.py` に `highlight_glow` を足す）。
2. **ジャケットとディスクレーベル**：文字の色を選べるようにし、CMYK の PDF でも出せるようにする。いまは `rust/src/printables.rs`（§239）で RGB の PDF、文字の色は決め打ち。最初の設定は RGB のまま。貼った CMYK の数字は印刷でそのまま出す。先に設計書と、画面と PDF の見本を 1 枚ずつ見せて、承認をもらう。
3. **1 つのメニューの見た目を、全部のメニューに適用**：先に見本と、適用されるもの・されないものの一覧を見せて、承認をもらう。ディスクのテーマ（§163）との関係で迷わない見せ方にする。取り消しは 1 回。
4. **設定をまとめて変えるファイル**：渡されたファイルを読み込むと、どこが何から何に変わるかの一覧を出し、実行するかを聞く。取り消しは 1 回。結果を記録していつでも見られる。手で直した所が優先（もう一度実行したときは最初は変えない側、記録から戻すときは残す）。何でも動かせるスクリプトにはしない（設定だけ）。先に設計書と見本。3 と一緒に設計できるかを見る。

2〜4 の順番は、2.5.0 のあとに持ち主に聞く。

## 進め方の決まり

- 画面や操作が変わるものは、設計と見本を先に見せ、承認が出てから作る。頼まれていない機能は足さない。
- 公開のリポジトリなので、使った人・公演・会場・スタジオの名前を書かない。例は架空の名前にする。
- 「版」と書かず「バージョン」と書く。README・説明書・画面の言葉は日英をそろえる。
- コミットの作者メールは info@seventh-well.com。main へは PR から。
