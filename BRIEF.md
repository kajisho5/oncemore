# oncemore 2.0 ティザー：自分への指示書

## ひとことで
**「同じディスク。新しいエンジン。」** 灰色のPythonが砕け、同じ破片が黄色いRustに組み直される。
その破片1つ1つが、最後に「57,063件の照合」になり、1枚のディスクになる。
約60秒、1920×1080、60fps。音に1コマも遅れない。

## 絶対に守ること
1. **全部が本物の光。** 光線追跡で描く。面光源、反射、影、空気中の光の筋、レンズのぼけ、動きのぶれを計算で出す。貼り絵や疑似3Dで済ませない。
2. **物には重さがある。** 落ちる、跳ねる、揺れ戻す、遅れてついてくる。等速で動くものを1つも置かない。
3. **1本の話でつなぐ。** 出てくる物は「立方体」と「ディスク」だけ。前の場面の物が、次の場面の物に変わる。ただの切り替えは、音の一撃の瞬間だけ。
4. **色は1度しか裏切らない。** 前半は灰色だけ。最初のひびから黄色が漏れ、そこから世界が黄色になる。虹はディスクの溝だけに出す。白は文字だけ。
5. **数字が主役。** N倍は、同じ1.6秒の中で実際にN回動かして見せる。10場面とも仕掛けを変える。数字は測った値だけを使い、盛らない。丸めて増やさない。
6. **近くで見ても耐える質感。** コンクリートの気泡、塗装の細かい傷、埃、面取りの光。単色の箱を置かない。
7. **画面の設計を固定する。** 余白110px、題は左上、時間は左下、倍率は立体。目が迷わない。
8. **一撃ごとに音がある。** 映像の衝撃と効果音を同じコマに置く。無音も使う。

## 場面
| 小節 | 曲 | 映像 |
|---|---|---|
| 1–2 | 立ち上がり | ディスクの縁から日の出。溝の虹が流れる。SAME DISC. / NEW ENGINE. |
| 3–4 | 低く長い音 | 盤面に潜る。溝の凹凸の上を低く飛び、霧の奥にPYTHONの石碑 |
| 5–6 | 一撃、せり上がり | ひびから光。溝を伝って光が手前へ走る |
| 7–8 | 一撃、無音 | 破裂して時間が止まる。破片の中をカメラが回る。REWRITTEN. |
| 9–10 | 本命の落ち | 破片が燃えて集まり、R・U・S・Tが1文字ずつ落ちる。鉄が一瞬で黄色い塗装に変わる |
| 11–20 | 落ち、うねり | 10の計測。1小節に1つ。仕掛けは全部違う |
| 21–22 | うねり | 天秤。30.6 MB と 8.2 MB |
| 23–26 | せり上がり | 57,063個の立方体が降り、ディスクになる |
| 27–28 | 一撃、静けさ | 真上から見たディスクが、そのまま「0」。0 DIFFERENCES |
| 29–32 | 最後の落ち | 「0」の穴に落ち、計測した部品の数だけ塔が立つ街を抜ける |
| 33–35 | 一撃、余韻 | 真上へ飛び上がると、塔の屋上がそのまま一覧表になる。ばん！ |
| 36–37 | 最後の一撃 | oncemore 2.0。この動画も、全コマRustで描いた |

## 合格の線
- どのコマで止めても、ポスターになる。
- 数字の場面は、音を消しても1.6秒で読める。
- ちらつき、ノイズ、文字の欠け、見切れが1つもない。全コマを自分の目で確かめてから出す。


## Said by the owner after the first whole draft (2026-12-22, 21:09)
- "最後の余韻とかもっと残してね": the end needs room. After the last hit the logo stands, the camera keeps a very slow
  drift, the dust settles, the music's tail (reverb and a low drone) dies away by itself, then a slow fade to black and
  about a second of black silence. At least 8 s from the last hit to the end (3.2 s in the draft). Every line of the end card
  must have come in fully and stand long enough to be read twice.
- "なんか解像度悪い？": the draft was 400x225 blown up to 960x540. The final is 1920x1080 (3D at 1600x900 or more).
- What 2.0 is: released as a normal version with all eight new things in it, not a beta. The end card says so ("in development" goes).
- "X用で1:1かiPhoneで綺麗に見える解像度で作ってもいいからね" (21:12): the film is made square, 1:1, for X on an iPhone. Every
  shot is composed again for the square: the subject fills the width, words are big enough to read on a phone (the
  smallest line about 13 pt at 390 pt wide, that is 40 px of 1200), nothing sits where the player's controls and
  the time are (bottom 90 px, corners).


## Rendering, second round (the user: "raise the whole pipeline to AAA level, whatever of it a film can use", 2026-12-22)

Everything below holds for every shot and every thing in it.

* Light: photographed studios (HDRI, CC0, polyhaven.com: wooden_studio_05, _17, _19, ferndale_studio_07), sampled by how bright they are, weighed against the surface's own sampling. One table (`sky()` in shots.rs) says which studio each shot stands in, how bright, turned how, and how much of it floors and black stages mirror. The camera never sees the studio itself.
* Surfaces: real ones (CC0, ambientcg.com: fingerprints, scratches, brushed metal, concrete, rust, flakes) give the slope, the roughness and the colour of every material (`skin()` in rt.rs). What gets too small to see makes the surface rougher instead of disappearing.
* Yellow things: enamel over a little metal, a coat that mirrors more, faces not quite even, wide round edges on the numbers.
* Between frames: each frame is helped by the two before and the two after it (`settle.rs`), followed point by point, only where it is the same thing in the same light as far as the noise lets one say. Edges get eight more samples.
* Print: ACES-like curve by the largest channel with a share by channel; darks a little cold, lights a little warm (`split`).
* Already physical before: reflections, contact shadows, blur of what moves, depth of field with seven blades, light in the air.
* Credits needed: none (CC0), but the repository's README says where they come from.
