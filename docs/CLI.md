# Chạy engine không cần giao diện (`python -m app.cli`)

Phần này để **dashboard** ([admin_vietsub_video](https://github.com/DVSoai/admin_vietsub_video)) hoặc script khác gọi engine theo từng bước.
Mỗi lệnh tương ứng với một node `engine.*` trên dashboard. App desktop vẫn chạy như cũ (`python main.py`).

CLI dùng **cùng cấu hình với app**: key AI, nguồn AI đang bật, ngôn ngữ, prompt, kiểu chữ, che chữ, logo… lấy từ `data/settings.json`.
Muốn đổi cài đặt thì mở app, chỉnh rồi lưu. Key mã hoá DPAPI nên CLI phải chạy **trên đúng tài khoản Windows** đã lưu key.

## Lệnh

| Lệnh | Việc | Kết quả (`data` của dòng `result`) |
|---|---|---|
| `info` | Kiểm tra engine, cấu hình, nguồn AI (không in key) | `protocol`, `data_dir`, `providers[{name, keys, model}]`, `bili_login`, `ffmpeg`… |
| `episodes <link>` | Danh sách tập của link: video nhiều phần (P1, P2…) hoặc tuyển tập (合集). Trang khác Bilibili = 1 tập | `title`, `kind` (`single`/`pages`/`season`), `count`, `current` (tập link đang trỏ tới), `episodes[{n, url, title, duration}]` |
| `download <link> [--out DIR] [--quality Q] [--no-subs] [--cookies firefox\|edge\|chrome]` | Tải video, Bilibili tải kèm phụ đề có sẵn | `video`, `title`, `site`, `subs[]` |
| `translate <video\|.srt> [--mode translate\|fix] [--only-transcribe] [--asr ENGINE] [--prompt TÊN] [--glossary PATH] [--batch N] [--threads N] [--rpm N] [--source L] [--target L] [--out-dir DIR]` | Nghe giọng nếu chưa có `.zh.srt`, rồi dịch | `src`, `vi`, `cues`, `untranslated[]`, `message` |
| `check <file.vi.srt> [--src file.zh.srt] [--fix-names auto\|PATH\|""] [--apply] [--limit N]` | Báo cáo cho cổng duyệt + sửa tên sai | `cues`, `src_cues`, `count_match`, `errors`, `warnings`, `items[]`, `names_fixed[]`, `names_fixed_applied` |
| `render <video> <file.vi.srt> [--out PATH] [--audio FILE] [--overwrite] [--overrides F.json]` | In phụ đề vào video theo tab Xuất video (ghi đè được bằng `--overrides`) | `out`, `size_mb` |
| `cut <video> --remove "10:25-hết" [--srt F]…` | Bỏ đoạn không phải nội dung phim (giới thiệu phim khác ở cuối, quảng cáo ở đầu). Ra `<tên>_cat.mp4` (video gốc giữ nguyên) + mọi `<tên>.<ngôn ngữ>.srt` dời giờ thành `<tên>_cat.<ngôn ngữ>.srt` | `video`, `subs{cũ: mới}`, `removed[[a,b]]`, `kept[[a,b]]`, `duration`, `new_duration` |
| `detect-logo <video> [--samples 36] [--max 4]` | Dò logo / watermark **đứng yên** ở mép khung | `regions[{x_pct, y_pct, w_pct, h_pct, start, end, score}]`, `frames`, `note` |
| `capcut-pack <video> <file.vi.srt> [--speed 0.8] [--no-video] [--overrides F.json] [--bgm] [--voice none\|auto\|<id>] [--voice-speed 1.2] [--out DIR]` | Gói kéo vào CapCut: phụ đề (giãn theo tốc độ), video đã che chưa in phụ đề, nhạc nền, giọng VieNeu, `HUONG_DAN.txt` | `dir`, `files{srt, video, bgm, voice, guide}`, `cues`, `duration` |
| `suggest <file.vi.srt> [--video V] [--overrides F.json] [--frames 8] [--no-frames] [--no-ai] [--examples "a\|b"] [--note TEXT] [--out DIR]` | Gợi ý đăng YouTube: tiêu đề, mô tả, hashtag, chữ + prompt thumbnail, mô-típ của tập, khung hình đẹp đã che chữ gốc | `titles`, `description`, `hashtags`, `thumbnail_text`, `thumbnail_prompt`, `thumbnail_prompt_vi`, `characters`, `genres`, `motifs`, `motif_names`, `frames[{at, path, score}]`, `dir`, `txt`, `json` |
| `preview <video> [--sub vi.srt] [--overrides F.json] [--at 30,95] --out DIR` | Ảnh xem thử để duyệt trước khi xuất | `frames[{at, raw, before, after}]`, `width`, `height`, `applied{cover, regions, logo}` |
| `ask --system-file S.txt --user-file U.txt [--timeout 90]` | Hỏi AI một câu bằng key đã lưu, thử lần lượt các key (ô chat của dashboard) | `text`, `provider` |
| `ai-keys` | Mọi nhà cung cấp AI (nhà có gói miễn phí lên trước) + key đã lưu, **chỉ 4 ký tự cuối** | `providers[{name, free, signup, note, enabled, model, model_retired, models[], keys[{n, tail}], in_use, undecryptable…}]`, `in_use[]`, `problem` |
| `ai-key-add <key> [--provider auto\|TÊN] [--model M] [--no-check]` | Thêm một key: đoán nhà theo tiền tố key, thử gọi AI một câu, rồi lưu (mã hoá DPAPI) + bật nhà đó | `provider`, `check`, `entry`, `state` |
| `ai-key-set <nhà> [--enable\|--disable] [--model M] [--base-url URL] [--remove N]… [--remove-all]` | Bật/tắt, đổi model, xoá key số N / xoá hết. Bật mà model đã ngừng thì tự đổi sang model còn chạy | `provider`, `entry`, `state` |
| `ai-key-test [nhà]` | Thử từng key đã lưu (mặc định mọi nhà đang dùng) | `results[{provider, n, tail, ok, msg, model}]`, `ok`, `total` |

Tuỳ chọn chung (đặt **trước** tên lệnh): `--config PATH` (file settings.json khác), `--stop-file PATH` (tạo file này để dừng êm).
Biến môi trường `VIETSUB_DATA` đổi thư mục `data/` (prompt, settings.json).

Quy ước tên file giữ như app: `tap1.mp4` → `tap1.zh.srt` → `tap1.vi.srt` → `tap1.vietsub.mp4`.
Dịch file `tap1.zh.srt` thì ra `tap1.vi.srt` (không phải `tap1.zh.vi.srt`). `render` **không ghi đè** file đã có nếu thiếu `--overwrite`.

### Bảng thuật ngữ và bảng tên sai

- `<thư mục phim>/thuat_ngu.json`: thuật ngữ bắt buộc khi dịch (app có sẵn, sửa trong tab Dịch). `translate` tự dùng nếu có.
- `<thư mục phim>/sua_ten.json`: tên AI hay dịch sai, `check` tự thay. `--apply` ghi vào file và giữ bản cũ `.bak`.

```json
{"fix": [{"wrong": "Kỷ Bạch", "right": "Quý Bạch"}, {"wrong": "đồ ăn vặt", "right": "linh thạch"}]}
```

### Ghi đè cài đặt xuất (`--overrides`)

File JSON. Khoá nào không có thì giữ nguyên như cài đặt của app. Dashboard dùng file này để lưu **mẫu theo bộ phim**.

```json
{
  "cover":   {"mode": "blur", "y_pct": 82, "h_pct": 12, "x_pct": 5, "blur": 30},
  "regions": [{"x_pct": 0, "y_pct": 0, "w_pct": 44, "h_pct": 10, "mode": "blur", "blur": 25, "start": 0, "end": 0}],
  "logo":    {"path": "D:\kenh\logo.png", "pos": "tr", "size": 12, "opacity": 90},
  "style":   {"font_family": "Arial", "size_pct": 5.2, "text_color": "#FFE14D"}
}
```

- `cover`: dải che phụ đề gốc (`mode`: `none`, `blur`, `box`, `erase`).
- `regions`: **thay toàn bộ** danh sách vùng xoá / làm mờ (logo cũ). `start`/`end` tính bằng giây, `0/0` = cả video.
- `logo`: logo của bạn (`path` rỗng = không chèn). File logo không tồn tại thì lệnh báo lỗi, thoát mã 2.

### Dò logo và ảnh xem thử

- `detect-logo` lấy mẫu 36 khung hình rải đều cả video (cỡ 480px, đen trắng), xét theo **nhiều đoạn thời gian chồng nhau**. Vùng nào **không đổi theo thời gian nhưng có nét** và nằm gần mép khung (dải trên/dưới 28%, trái/phải 22%) thì được coi là logo.
  - Phụ đề in sẵn đổi theo từng câu nên không bị nhận nhầm. Viền đen không có nét nên cũng bị bỏ qua.
  - Logo chỉ xuất hiện một đoạn thì trả kèm `start`/`end`.
- **Không bắt được:**
  - watermark **di chuyển liên tục** (kiểu chống cắt, nhảy chỗ vài giây một lần);
  - logo nằm giữa khung;
  - video gần như ảnh tĩnh.

  Các trường hợp này `note` sẽ nhắc khoanh tay.
- `preview` ra 3 ảnh cho mỗi thời điểm:
  - `raw`: ảnh gốc;
  - `before`: ảnh gốc có **khung cam** (dải che phụ đề gốc) và **khung đỏ** (vùng logo sẽ xoá/làm mờ);
  - `after`: giống hệt khi xuất, tức đã che, đã làm mờ, có phụ đề Việt và logo của bạn.

### Gói CapCut (`capcut-pack`)

Dành cho cách làm "bước cuối xuất trong CapCut". Lệnh **không đụng vào file dự án CapCut** (bản mới mã hoá dự án), chỉ tạo file thường trong thư mục `<tên>_capcut/`:

| File | Khi nào | Ghi chú |
|---|---|---|
| `<tên>.vi.srt` | luôn có | thời gian chia cho `--speed` (0.8 → giãn 1,25 lần). CapCut: Văn bản → Nhập phụ đề |
| `<tên>.capcut.mp4` | trừ khi `--no-video` | đã che phụ đề gốc, làm mờ logo cũ, chèn logo theo cài đặt + `--overrides`, đã đổi tốc độ, **chưa in phụ đề Việt** |
| `nhac_nen.wav` | `--bgm` | dùng lại `<tên>_long_tieng/instrumental.wav` nếu tab Lồng tiếng đã tách, không thì tách bằng UVR (cần onnxruntime, thiếu thì thoát mã 3) |
| `giong_viet.wav` | `--voice auto` hoặc id giọng VieNeu | một file dài bằng video, mỗi câu nằm đúng thời điểm (đọc nhanh tối đa `--max-speed` nếu không vừa). `--voice-speed 1.2` = 120% như tool CapCut. Thiếu VieNeu thì thoát mã 3 |
| `HUONG_DAN.txt` | luôn có | các bước kéo vào CapCut. Mặc định hướng dẫn dùng **Text to speech của CapCut Pro** (chọn tất cả phụ đề → chọn giọng) |

Mọi file bắt đầu từ giây 0, nên kéo vào timeline ở 0:00 là khớp với nhau.

### Tiêu đề & thumbnail (`suggest`)

Mặc định ghi vào `<tên>_capcut/goi_y/` (hoặc `--out`):

| File | Nội dung |
|---|---|
| `goi_y.json` | giống `result` (trừ `dir/txt/json`) |
| `tieu_de_mo_ta.txt` | 5 tiêu đề, mô tả, hashtag, chữ trên thumbnail, prompt tạo thumbnail (tiếng Anh, dán vào ChatGPT / Gemini kèm thumbnail mẫu), nhân vật, thể loại, mô-típ kèm mẫu tiêu đề |
| `khung_hinh/khung_01_00m16s.jpg`… | `--frames` khung hình 1280px nét, khác cảnh nhau. Có `--overrides` thì ảnh đã che phụ đề Trung + logo cũ (không chèn logo của bạn) |

- AI dùng nguồn đang bật ở Cài đặt AI (như lệnh `translate`). Không có key → thoát mã 3; `--no-ai` chỉ chọn khung hình.
- `--examples "tiêu đề cũ 1|tiêu đề cũ 2"`: AI bắt chước phong cách tiêu đề kênh. `--note`: ghi chú thêm cho AI.
- `motifs` là key trong `app/genres.py` (vd `su_ton`, `he_thong`, `gia_heo`); key AI bịa ra bị bỏ.
- Không tự vẽ ảnh thumbnail: cần key tạo ảnh (vd Gemini), sẽ thêm sau.

### Prompt riêng (`--prompt`)

- `translate --prompt TÊN` đọc `data/prompts/TÊN`; đưa **đường dẫn đầy đủ** thì đọc đúng file đó (dashboard ghép prompt chung + prompt của bộ phim + ghi chú dịch lại vào một file rồi truyền vào). Dòng bắt đầu bằng `#` không gửi cho AI.

### Key AI (`ai-*`)

- Tên nhà gõ ngắn được: `groq`, `nvidia`, `tùy chỉnh` (khớp phần đầu tên).
- Ghi `settings.json` chỉ đụng đúng nhà được sửa; nhà khác giữ nguyên, kể cả key không giải mã được.
- App desktop đang mở thì lưu đè cấu hình nó đang giữ khi đóng: sửa key ở dashboard xong nên mở lại app.

### Thể loại và mô-típ (`app/genres.py`)

- `THE_LOAI`: truyện tranh động (动态漫/漫剧), huyền huyễn (玄幻), tu tiên (修仙), nam tần sảng văn (男频爽文), đô thị tu tiên.
- `MOTIFS`: mô-típ hút view chia 4 nhóm (nhân vật nữ / nam chính / tình tiết / định dạng), mỗi cái có tag tiếng Trung, từ khoá tìm Bilibili, lượt xem video top đầu (đo 30/11/2026), nghĩa, mẫu tiêu đề, gợi ý thumbnail. Thị hiếu đổi nhanh nên thỉnh thoảng đo lại.

## Giao thức đầu ra (protocol 1)

stdout **chỉ** có JSON Lines (UTF-8), mỗi dòng một object, luôn có `type` và `ts` (giây Unix):

| `type` | Trường | Khi nào |
|---|---|---|
| `start` | `cmd`, `protocol`, `pid` | dòng đầu tiên |
| `log` | `msg` | log cho người đọc |
| `progress` | `pct` (0–100), có thể kèm `done`, `total`, `stage`, `info`, `speed` | tối đa ~4 lần/giây |
| `event` | `data` (vd `{"type":"stage","stage":"translate","text":"…"}`) | tiến trình chi tiết của bước dịch |
| `result` | `cmd`, `ok: true`, `seconds`, `data` | dòng cuối khi xong |
| `error` | `msg`, `code`, `stopped` | dòng cuối khi lỗi hoặc bị dừng |

Mọi thứ khác (print của thư viện, traceback) đi ra **stderr**. Dashboard đọc stdout theo dòng, bỏ qua dòng không phải JSON.

### Mã thoát

| Mã | Nghĩa | Dashboard nên |
|---|---|---|
| 0 | Xong | chạy node tiếp theo |
| 1 | Lỗi khi chạy (mạng, AI, ffmpeg…) | thử lại theo cấu hình node, rồi báo lỗi |
| 2 | Sai tham số / thiếu file / file đích đã có | báo lỗi, **không** thử lại |
| 3 | Thiếu cấu hình (chưa có key AI, không đọc được settings.json) | báo người dùng mở app để cài |
| 130 | Bị dừng (`--stop-file`, Ctrl+C, CTRL_BREAK_EVENT) | đánh dấu job "đã dừng" |

### Dừng êm

Cách khuyên dùng: truyền `--stop-file <đường dẫn>`, muốn dừng thì tạo file đó. CLI tự dừng trong khoảng 1 giây (chờ request AI đang chạy xong) và thoát 130.
Có thể gửi `CTRL_BREAK_EVENT` nếu chạy tiến trình với `CREATE_NEW_PROCESS_GROUP`. Kill thẳng thì file đang ghi có thể dở dang.

## Ví dụ

```powershell
python -m app.cli info
python -m app.cli download "https://www.bilibili.com/video/BV1ze4s6gEqA" --out D:\phim\quy-bach
python -m app.cli translate D:\phim\quy-bach\tap1130.mp4
python -m app.cli check D:\phim\quy-bach\tap1130.vi.srt --apply
python -m app.cli render D:\phim\quy-bach\tap1130.mp4 D:\phim\quy-bach\tap1130.vi.srt
```

## Cấu trúc code

- `app/cli.py`: phân tích tham số, giao thức JSON Lines, dừng êm.
- `app/config.py`: đọc settings.json, dựng nguồn AI / cài đặt dịch / cài đặt xuất video (không Qt).
- `app/pipeline.py`: `TranslateRun` (nghe giọng + dịch) dùng chung với tab Dịch (`gui.Worker` chỉ bọc lại).
- `app/checks.py`: `problems()`, `check_cues()`, bảng tên sai, dùng chung với bảng sửa phụ đề.
- `app/detect.py`: `detect_logos()` (dò logo đứng yên theo đoạn thời gian), `boxes_filter()` / `still()` cho ảnh xem thử.
- `config.apply_overrides()`: áp `--overrides` lên cài đặt xuất của app.
- `app/suggest.py`: `build_suggest()` (tiêu đề, mô tả, hashtag, prompt thumbnail, khung hình đẹp); `app/genres.py`: thể loại + mô-típ.
- `app/cutter.py`: `cut()` bỏ đoạn video (trim/concat, nén lại) + `map_cues()` dời giờ phụ đề.
- `app/ai_keys.py`: danh sách nhà + link lấy key miễn phí, `check_key()`, `update_provider()` (dùng chung với hộp thoại “Kết nối AI miễn phí”).
- `app/capcut_pack.py`: `build_pack()` cho Gói CapCut (dùng chung với nút “Gói CapCut” ở tab Xuất video).
- Test: `python tests/run_check.py tests/test_cli.py`.

Chưa có lệnh lồng tiếng (`dub`): bước này cần người duyệt nhân vật và giọng giữa chừng, sẽ thêm sau.
