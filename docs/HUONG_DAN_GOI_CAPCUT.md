# Gói CapCut — làm bước cuối trong CapCut

Dành cho cách làm: **tool lo phần lặp lại** (tải, dịch, che chữ gốc, logo), **bạn xuất video trong CapCut Pro** (bản máy tính hay bản web đều được).
Không có tab mới. Tính năng nằm ở **tab Xuất video**: bấm **📦 Gói CapCut** thay vì *Xuất video*.

## 1. Chuẩn bị ở tab Xuất video

![Tab Xuất video có nút Gói CapCut](giao-dien/10-xuat-video-goi-capcut.png)

1. **Chọn video** và **phụ đề Việt** (`.vi.srt`). Thường bạn vừa dịch xong ở tab Dịch, hoặc dùng tab Tự động.
2. **Che chữ cứng**: chọn *Làm mờ* (hoặc *Xoá*, *Phủ hộp*), rồi kéo dải che cho trùng dòng chữ Trung. Khung xanh nét đứt trên ảnh xem trước là vùng sẽ bị che.
3. **Logo / vùng chỉnh sửa** (phần *Khung hình & logo*):
   - chọn file logo `.png` của bạn, góc đặt, cỡ;
   - khoanh vùng logo cũ cần xoá hoặc làm mờ.
4. Kiểu chữ ở tab này **không ảnh hưởng tới Gói CapCut**, vì phụ đề sẽ được chỉnh kiểu trong CapCut.
5. Bấm **📦 Gói CapCut** ở thanh dưới (cạnh *Xuất video*).

## 2. Chọn nội dung gói

![Hộp thoại Gói CapCut](giao-dien/11-hop-thoai-goi-capcut.png)

| Tuỳ chọn | Ý nghĩa |
|---|---|
| **Tốc độ video** | Như ô Tốc độ trong CapCut. Vd **0.8** khi bạn muốn giảm tốc để giọng đọc kịp. Phụ đề, giọng đọc và nhạc nền tự giãn theo |
| **Xuất video đã che phụ đề gốc + logo** | Tạo `tên.capcut.mp4`: đã che chữ Trung, làm mờ logo cũ, chèn logo của bạn, **chưa in phụ đề Việt**. Bỏ chọn nếu bạn muốn tự che trong CapCut (nhân đôi lớp + Blur + Mask) |
| **Nhạc nền bỏ giọng gốc** | Tạo `nhac_nen.wav`. Cần đã cài phần tách giọng (`cai_long_tieng_gpu.bat` / `_cpu.bat`). Nếu tab Lồng tiếng đã tách thì dùng lại, không tách lại |
| **Giọng đọc** | **Dùng giọng CapCut Pro** (mặc định): tạo giọng ngay trong CapCut. **Tạo sẵn giọng VieNeu**: tool tạo `giong_viet.wav` dài bằng video, mỗi câu đúng chỗ (cần cài VieNeu) |
| **Tốc độ giọng VieNeu** | Chỉ dùng khi chọn VieNeu. Vd 120% khi video giảm còn 0.8 |

Bấm **Tạo gói**. Xong, bấm **Mở thư mục** để mở thư mục gói `tên_capcut/` cạnh video.

## 3. Trong thư mục gói có gì

```
Long Phụng tập 1_capcut/
├── Long Phụng tập 1.capcut.mp4   video đã che, chưa in phụ đề (nếu chọn)
├── Long Phụng tập 1.vi.srt       phụ đề Việt, đã giãn theo tốc độ
├── nhac_nen.wav                  nhạc nền bỏ giọng gốc (nếu chọn)
├── giong_viet.wav                giọng VieNeu (nếu chọn)
└── HUONG_DAN.txt                 các bước dưới đây, ghi riêng cho gói này
```

**Mọi file đều bắt đầu từ giây 0.** Kéo vào timeline ở 0:00 là khớp với nhau.

## 4. Làm trong CapCut

1. Tạo dự án mới, kéo `tên.capcut.mp4` vào timeline.
   - Nếu không xuất video đã che: dùng video gốc, nhớ chỉnh **Tốc độ** đúng bằng số đã chọn ở bước 2 (vd 0.8x), rồi tự che chữ Trung.
2. **Văn bản → Nhập phụ đề** (bản web: tab *Captions → Upload*), chọn `tên.vi.srt`. Chọn tất cả phụ đề để đổi font và hiệu ứng.
3. **Giọng đọc**:
   - Giọng CapCut Pro: chọn tất cả phụ đề → **Text to speech** → chọn giọng (vd *Cô gái hoạt ngôn*) → Áp dụng. Câu đọc không kịp thì chỉnh tốc độ giọng (vd 120%).
   - Giọng VieNeu: kéo `giong_viet.wav` vào timeline ở 0:00.
   - Tắt tiếng lớp video gốc nếu không muốn nghe giọng Trung.
4. **Nhạc nền**: kéo `nhac_nen.wav` vào 0:00. Nếu không có file này, chuột phải video → **Remove vocals**.
5. Xem lại một lượt, rồi **Xuất (Export)**.

## 5. Chạy không cần mở app (dashboard / script)

Gói CapCut còn chạy được bằng lệnh. Dashboard dùng lệnh này ở node **Gói CapCut**:

```powershell
python -m app.cli capcut-pack "D:\Phim\Long Phung\Long Phụng tập 1.mp4" "D:\Phim\Long Phung\Long Phụng tập 1.vi.srt" --speed 0.8
```

Danh sách tuỳ chọn đầy đủ: [CLI.md](CLI.md#gói-capcut-capcut-pack).

## Lưu ý

- Tool **không sửa file dự án CapCut** và **không gọi dịch vụ giọng đọc riêng của CapCut**. CapCut cập nhật bản nào cũng không làm hỏng gói, tài khoản Pro cũng an toàn.
- Thiếu phần tách giọng hoặc VieNeu thì tool báo rõ cần chạy `cai_long_tieng_*.bat`. Các phần còn lại của gói vẫn tạo được nếu bạn bỏ chọn hai tuỳ chọn đó.
