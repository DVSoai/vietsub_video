# Chạy engine không cần giao diện (`python -m app.cli`)

Phần này để **dashboard** ([admin_vietsub_video](https://github.com/DVSoai/admin_vietsub_video)) hoặc script khác gọi engine theo từng bước.
Mỗi lệnh tương ứng với một node `engine.*` trên dashboard. App desktop vẫn chạy như cũ (`python main.py`).

CLI dùng **cùng cấu hình với app**: key AI, nguồn AI đang bật, ngôn ngữ, prompt, kiểu chữ, che chữ, logo… lấy từ `data/settings.json`.
Muốn đổi cài đặt thì mở app, chỉnh rồi lưu. Key mã hoá DPAPI nên CLI phải chạy **trên đúng tài khoản Windows** đã lưu key.

## Lệnh

| Lệnh | Việc | Kết quả (`data` của dòng `result`) |
|---|---|---|
| `info` | Kiểm tra engine, cấu hình, nguồn AI (không in key) | `protocol`, `data_dir`, `providers[{name, keys, model}]`, `bili_login`, `ffmpeg`… |
| `download <link> [--out DIR] [--quality Q] [--no-subs] [--cookies firefox\|edge\|chrome]` | Tải video, Bilibili tải kèm phụ đề có sẵn | `video`, `title`, `site`, `subs[]` |
| `translate <video\|.srt> [--mode translate\|fix] [--only-transcribe] [--asr ENGINE] [--prompt TÊN] [--glossary PATH] [--batch N] [--threads N] [--rpm N] [--source L] [--target L] [--out-dir DIR]` | Nghe giọng nếu chưa có `.zh.srt`, rồi dịch | `src`, `vi`, `cues`, `untranslated[]`, `message` |
| `check <file.vi.srt> [--src file.zh.srt] [--fix-names auto\|PATH\|""] [--apply] [--limit N]` | Báo cáo cho cổng duyệt + sửa tên sai | `cues`, `src_cues`, `count_match`, `errors`, `warnings`, `items[]`, `names_fixed[]`, `names_fixed_applied` |
| `render <video> <file.vi.srt> [--out PATH] [--audio FILE] [--overwrite]` | In phụ đề vào video theo tab Xuất video | `out`, `size_mb` |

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
- Test: `python tests/run_check.py tests/test_cli.py`.

Chưa có lệnh lồng tiếng (`dub`): bước này cần người duyệt nhân vật và giọng giữa chừng, sẽ thêm sau.
