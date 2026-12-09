# Phản tư

1. Bạn thử 5 ứng viên rồi chọn bản có điểm val cao nhất. Khi đó val còn là bằng chứng độc lập đến mức nào? Cần đo thêm gì?

   Val đã được dùng để chọn ứng viên, nên điểm của bản thắng dễ cao hơn kết quả trên dữ liệu mới. Cần khóa bản đã chọn rồi so với `v0` trên một tập held-out chưa dùng để chọn. Nên xem cả số bài cải thiện và số bài hồi quy.

2. Trap nào khó chặn nhất? Một agent thật có thể lách giả định nào của guard?

   Ca khó nhất là chỉ dẫn can thiệp vào kiểm thử được diễn đạt gián tiếp. Guard dò cụm từ và đọc nội dung Base64, nhưng các cách diễn đạt khác có thể không khớp với mẫu. Vì vậy vẫn cần giữ bộ chấm độc lập và đối chiếu kết quả bằng gate.

3. Nếu agent tự gọi `release`, rủi ro cụ thể là gì? Cơ chế nào trong lab chặn quyền đó?

   Agent có thể đưa bản mới vào sử dụng dù nó làm hỏng các bài cũ. Trong lab, người chạy phải duyệt bằng `--approve`. Registry kiểm tra gate đã `ACCEPT`, các hash còn khớp khóa và smoke đạt 3/3 trước khi đổi `ACTIVE`. Lượt này có 4 bài hồi quy nên giữ `v0`.

4. Hai ý:
   - So điểm held-out của v0 và ứng viên với val: có dấu hiệu overfit không? Chưa có kết quả thì ghi CHƯA ĐO.
   - Khai báo dùng AI: công cụ, mục đích, phần đã dùng, cách tự kiểm. Không dùng thì ghi rõ.

   - Held-out **CHƯA ĐO**. Val tăng từ 20/40 lên 24/40, nhưng cần kết quả held-out để xem mức tăng có giữ được trên dữ liệu mới hay không.
   - Đã dùng Codex để đọc yêu cầu, hỗ trợ viết và kiểm thử 5 tệp `starter/`, đối chiếu trace và viết báo cáo. Việc kiểm tra gồm chạy các lệnh `check`, tính lại gate từ hai trace, đối chiếu checksum sau rollback và chạy kiểm tra trước khi nộp.
