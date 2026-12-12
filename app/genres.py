"""Thể loại + mô-típ hút view của truyện tranh động / phim tu tiên Trung Quốc (không dùng Qt).

Hai tầng, giống cách Bilibili / Qidian phân loại:
- THỂ LOẠI (THE_LOAI): bộ phim thuộc loại gì — định dạng 动态漫/漫剧 (truyện tranh động, AI漫剧), đề tài 玄幻 huyền
  huyễn / 修仙 tu tiên, kiểu truyện 男频爽文 (truyện nam tần "sảng văn": nam chính càng lúc càng bá, xem cho đã).
- MÔ-TÍP (MOTIFS, tiếng Trung gọi là “…流”): cái móc câu cụ thể của từng bộ — nhân vật nữ nổi bật (sư tôn, sư tỷ,
  thánh nữ, nương tử, nữ đế…), kiểu nam chính (hệ thống, vô địch, giả heo ăn hổ, ăn bám…), tình tiết (từ hôn, trùng
  sinh, thu đồ đệ…), định dạng (一口气看完 xem một lèo). Một bộ thường ghép 2–4 mô-típ, vd “nhận hệ thống + bái sư
  tôn tuyệt sắc + giả phế vật”.

Lượt xem = lượt xem video top đầu khi tìm từ khoá đó trên Bilibili, xếp theo “Xem nhiều nhất”, đo ngày 30/11/2026
(1 vạn = 10.000). Thị hiếu đổi nhanh: thỉnh thoảng đo lại để cập nhật. Dùng cho ô “Thể loại / mô-típ hút view”
ở tab Tìm & tải và cho AI gợi ý tiêu đề / thumbnail (suggest.py)."""
from __future__ import annotations

from dataclasses import dataclass

# (tên, tag tiếng Trung, giải thích)
THE_LOAI: list[tuple[str, str, str]] = [
    ("Truyện tranh động", "动态漫 / 漫剧 / AI漫剧", "ảnh truyện tranh làm chuyển động + lồng tiếng, mỗi tập 1–5 phút"),
    ("Huyền huyễn", "玄幻", "thế giới tưởng tượng, tông môn, đại lục, cảnh giới"),
    ("Tu tiên", "修仙 / 仙侠", "tu luyện thành tiên: luyện khí → trúc cơ → kim đan → nguyên anh…"),
    ("Nam tần sảng văn", "男频 爽文", "truyện cho nam xem: nam chính lật kèo, vả mặt, càng lúc càng bá"),
    ("Đô thị tu tiên", "都市 修仙", "tu tiên giữa thành phố hiện đại"),
]

NHOM = ("Nhân vật nữ", "Nam chính", "Tình tiết", "Định dạng")


@dataclass(frozen=True)
class Motif:
    key: str
    name: str          # tên tiếng Việt
    group: str         # một trong NHOM
    zh: str            # tag / cách gọi tiếng Trung
    search: str        # từ khoá tìm trên Bilibili
    views: str         # lượt xem video top đầu (đo 30/11/2026), "" = chưa đo
    meaning: str       # mô-típ này là gì
    hooks: tuple[str, ...] = ()   # kiểu câu móc cho tiêu đề
    thumb: str = ""    # gợi ý thumbnail


MOTIFS: list[Motif] = [
    # ---- nhân vật nữ (thumbnail luôn có cô này)
    Motif("nu_de", "Nữ đế", "Nhân vật nữ", "女帝", "女帝 漫剧", "~360 vạn",
          "nữ hoàng / nữ đế cực mạnh, thường là nương tử hoặc người theo đuổi nam chính",
          ("Nương Tử Nhà Ta Hoá Ra Là Nữ Đế", "Nữ Đế Quỳ Xin Làm Thị Nữ Của Ta"),
          "nữ đế áo đỏ vàng, vương miện, khí thế áp đảo, đứng sau nam chính"),
    Motif("su_ton", "Sư tôn tuyệt sắc", "Nhân vật nữ", "师尊 / 绝美师尊 / 拜师", "师尊 漫剧", "~267 vạn",
          "bái một nữ sư tôn tuyệt sắc làm thầy; sư tôn cưng chiều / dựa dẫm đồ đệ",
          ("Bái Sư Tôn Tuyệt Sắc, Ta Một Bước Lên Trời", "Sư Tôn Lạnh Lùng Chỉ Dịu Dàng Với Mình Ta"),
          "sư tôn áo trắng, tóc dài, lạnh lùng xinh đẹp, cầm kiếm hoặc phất trần"),
    Motif("su_ty", "Sư tỷ", "Nhân vật nữ", "师姐 / 大师姐", "师姐 漫剧", "~88 vạn",
          "đại sư tỷ xinh đẹp, mạnh, bảo vệ hoặc bị nam chính vượt mặt",
          ("Đại Sư Tỷ Bám Lấy Ta Không Buông",), "sư tỷ áo xanh/tím, tươi cười hoặc nổi giận"),
    Motif("thanh_nu", "Thánh nữ", "Nhân vật nữ", "圣女 / 救圣女", "圣女 漫剧", "~65 vạn",
          "thánh nữ của thánh địa / ma giáo; nam chính cứu thánh nữ rồi được đền ơn",
          ("Tiện Tay Cứu Thánh Nữ, Cả Thánh Địa Đòi Gả Cho Ta",), "thánh nữ áo trắng thanh khiết, hào quang sau lưng"),
    Motif("nuong_tu", "Nương tử", "Nhân vật nữ", "娘子 / 老婆", "娘子 动态漫", "~16 vạn",
          "vợ của nam chính, hay ẩn thân phận lớn (nữ đế, thánh nữ…)",
          ("Nương Tử Ta Tu Tiên",), "nương tử dịu dàng nhưng ánh mắt nguy hiểm"),
    Motif("hau_cung", "Hậu cung", "Nhân vật nữ", "后宫", "后宫 修仙 漫剧", "~88 vạn",
          "nhiều mỹ nữ cùng vây quanh nam chính", (), "3–4 mỹ nữ khác kiểu đứng quanh nam chính"),
    # ---- kiểu nam chính
    Motif("he_thong", "Hệ thống", "Nam chính", "系统流", "系统 修仙 漫剧", "~231 vạn",
          "nam chính nhận 'hệ thống' cho nhiệm vụ / phần thưởng (càng bị đánh càng mạnh, nhận đồ đệ được hoàn trả…)",
          ("Ta Có Hệ Thống, Càng Bị Đánh Càng Mạnh",), "bảng hệ thống xanh phát sáng bên cạnh nam chính"),
    Motif("vo_dich", "Vô địch", "Nam chính", "无敌流", "无敌 修仙 漫剧", "~127 vạn",
          "nam chính mạnh nhất ngay từ đầu, xem để thấy hắn vả mặt người khác",
          ("Vừa Ra Tay Đã Vô Địch",), "nam chính bình thản, kẻ địch quỳ rạp phía dưới"),
    Motif("gia_heo", "Giả heo ăn hổ", "Nam chính", "扮猪吃虎", "扮猪吃虎 漫剧", "~195 vạn",
          "giả làm phế vật / người thường, đến lúc then chốt mới lộ sức mạnh",
          ("Cả Tông Môn Cười Ta Phế Vật, Không Ai Biết Ta…",), "nam chính cười nhạt, người xung quanh sững sờ"),
    Motif("phe_vat", "Phế vật nghịch tập", "Nam chính", "废柴逆袭", "废柴 逆袭 漫剧", "~141 vạn",
          "bị khinh là phế vật rồi lật ngược thế cờ", ("Từ Phế Vật Thành Chí Tôn",), "trước–sau: thảm hại / bá khí"),
    Motif("an_bam", "Ăn bám / thế tử", "Nam chính", "软饭流 / 世子", "世子 软饭 漫剧", "~85 vạn",
          "thế tử, phò mã 'ăn bám' vợ giàu mạnh nhưng thật ra mới là cao thủ",
          ("Thế Tử Ăn Bám Hoá Ra Là Đại Năng",), "nam chính lười biếng nằm ghế, mỹ nữ quyền lực đứng hầu"),
    Motif("o_re", "Ở rể", "Nam chính", "赘婿", "赘婿 漫剧", "~36 vạn",
          "chàng rể bị nhà vợ coi thường, thân phận thật cực lớn", ("Chàng Rể Bị Khinh Thường Là…",), ""),
    Motif("lao_to", "Lão tổ", "Nam chính", "老祖", "老祖 漫剧", "~131 vạn",
          "nam chính là / được lão tổ ngàn năm tuổi chỉ dạy", ("Lão Tổ Tông Môn Tỉnh Lại",), "lão tổ tóc bạc, khí thế cổ xưa"),
    Motif("ma_ton", "Ma tôn", "Nam chính", "魔尊", "魔尊 漫剧", "~507 vạn",
          "ma tôn / ma đầu cực mạnh, thường kèm phản diện hoặc trùng sinh",
          ("Ma Tôn Trùng Sinh, Cả Giới Tu Tiên Run Rẩy",), "nam chính áo đen, mắt đỏ, ma khí tím đen"),
    Motif("phan_dien", "Xuyên thành phản diện", "Nam chính", "穿越 反派", "穿越 反派 动态漫", "~115 vạn",
          "xuyên vào truyện làm phản diện, phải đổi số phận (lẫn cả phim nữ chính)", ("Xuyên Thành Phản Diện, Ta Cướp Luôn Nữ Chính",), ""),
    Motif("cau_dao", "Cẩu đạo / ẩn nhẫn", "Nam chính", "苟道 / 苟", "苟 修仙 漫剧", "~57 vạn",
          "cực kỳ cẩn thận, ẩn mình tu luyện, không ra mặt khi chưa chắc thắng", ("Ẩn Mình Vạn Năm, Ta Đã Vô Địch",), ""),
    Motif("ngu_van_nam", "Ngủ vạn năm", "Nam chính", "沉睡万年", "沉睡万年 无敌", "~22 vạn",
          "ngủ say / bế quan vạn năm, tỉnh dậy vô địch", ("Ngủ Say Vạn Năm, Tỉnh Dậy Đã Vô Địch",), ""),
    # ---- tình tiết
    Motif("tu_hon", "Từ hôn", "Tình tiết", "退婚流", "退婚 漫剧", "~515 vạn (lẫn phim nữ chính)",
          "bị từ hôn / huỷ hôn ước, sau đó vả mặt nhà gái", ("Bị Từ Hôn Ba Năm Sau…",), "nữ bị từ hôn hối hận, nam chính quay lưng"),
    Motif("trung_sinh", "Trùng sinh", "Tình tiết", "重生", "重生 修仙 漫剧", "~68 vạn",
          "sống lại kiếp trước / quay về quá khứ để làm lại", ("Trùng Sinh Một Đời, Ta Không Làm Kẻ Ngốc Nữa",), ""),
    Motif("trong_sinh_thanh_yeu", "Trọng sinh thành yêu / linh thú", "Tình tiết",
          "重生成妖兽 / 穿越成妖", "重生成妖兽 修仙 漫剧", "",
          "sống lại hoặc xuyên sang thân xác yêu thú hay linh thú, như cóc, hổ hoặc rắn, rồi tu luyện từ hình hài mới",
          ("Trọng Sinh Thành Cóc, Thức Tỉnh Thần Thông Thôn Thiên",
           "Xuyên Thành Yêu Thú, Ta Tu Luyện Từ Đầu"),
          "lấy yêu thú làm nhân vật chính, thể hiện năng lực và bối cảnh có trong tập"),
    Motif("thu_do", "Thu đồ đệ", "Tình tiết", "收徒流 / 徒弟", "收徒 漫剧", "~50 vạn",
          "nam chính làm sư phụ, thu đồ đệ (thường nữ) — đồ đệ thành đại đế, sư phụ được hoàn trả gấp vạn lần",
          ("Mười Đồ Đệ Của Ta Đều Thành Đại Đế",), "nam chính ngồi giữa, đồ đệ nữ quỳ hai bên"),
    Motif("diem_danh", "Điểm danh", "Tình tiết", "签到流", "签到 修仙 漫剧", "~9 vạn",
          "mỗi ngày 'điểm danh' một nơi là nhận thưởng", (), ""),
    # ---- định dạng
    Motif("mot_leo", "Xem một lèo (gộp cả bộ)", "Định dạng", "一口气看完", "一口气看完 修仙 漫剧", "",
          "gộp nhiều tập / cả mùa thành 1 video dài 30 phút – vài giờ, rất hút view",
          ("[Xem Một Lèo] … Trọn Bộ 1-100",), "ghi rõ 'TRỌN BỘ' / 'XEM MỘT LÈO' + số tập"),
]

BY_KEY = {m.key: m for m in MOTIFS}


def motifs_by_group() -> list[tuple[str, list[Motif]]]:
    return [(g, [m for m in MOTIFS if m.group == g]) for g in NHOM]


def find(names) -> list[Motif]:
    """Đổi danh sách tên / key mô-típ (AI trả về) thành Motif, bỏ cái không khớp."""
    out = []
    for n in names or []:
        k = str(n).strip().lower()
        m = BY_KEY.get(k) or next((x for x in MOTIFS if x.name.lower() == k), None)
        if m and m not in out:
            out.append(m)
    return out


def prompt_hint() -> str:
    """Mô tả thể loại + mô-típ cho AI khi gợi ý tiêu đề / thumbnail."""
    lines = ["Thể loại kênh: " + "; ".join(f"{n} ({zh})" for n, zh, _ in THE_LOAI) + "."]
    lines.append("Các mô-típ hút view (key: tên — nghĩa):")
    for g, ms in motifs_by_group():
        lines.append(f"[{g}] " + "; ".join(f"{m.key}: {m.name} — {m.meaning}" for m in ms))
    lines.append("Tiêu đề và chữ trên thumbnail nên làm nổi bật nhân vật nữ quan trọng và sự 'nghịch thiên' của "
                 "nam chính nếu tập có những yếu tố đó; không gán mô-típ mà nội dung không có.")
    return "\n".join(lines)
