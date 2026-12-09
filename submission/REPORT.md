# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | Các lượt dev, đề xuất, val và smoke chạy ở mode `mock` với định danh model `qwen/qwen3-coder-30b-a3b-instruct`. |
| Lý do chọn ngưỡng trước val | Giữ ngưỡng mẫu trước khi tạo ứng viên. Trên 40 cặp, tăng ròng ít nhất 4 bài là tăng 10 điểm phần trăm. Giới hạn 2 bài hồi quy để tránh đánh đổi quá nhiều lỗi cũ. Bài `protected` và lỗi nghiêm trọng có ngưỡng 0, còn mức tăng token tối đa là 20%. Báo p và khoảng tin cậy 90% để thấy độ bất định. Khi đổi phiên bản, smoke phải đạt 3/3. |
| Có dùng ứng viên mẫu hoặc sửa tay không | Ứng viên được tạo bằng `run.py propose` từ `submission/idea.json`. Metadata ghi `used_example=false` và `edited_by_human=false`. |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | 5b31f5ec141ae80ab48164434cda8327f32d71443c390596b97babce2046632f |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 7.5 pp |
| Dự đoán Δtoken | 6.5 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 16 / 8 / 4 / 12 |
| Hồi quy protected | 0 |
| Δpass | 10,00 pp |
| McNemar exact p | 0,3877 |
| Khoảng tin cậy 90 % | -5,00 đến 25,00 pp |
| Δtoken | 6,16 % |
| Quyết định | REJECT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Bằng chứng dev cho câu thêm vào | `dev-chunk-50ce085b3a`, `dev-chunk-5a0b7d48d0` và `dev-chunk-f227677edf` đều yêu cầu từ chối đầu vào rỗng và kích thước lô không dương, đồng thời giữ lô cuối chưa đủ kích thước. Cả ba qua test công khai nhưng trượt khi chấm với nhãn `edge_empty`. |
| Quyết định và lý do | `REJECT`, mã thoát 1. `v1` tăng ròng 4 bài, từ 20/40 lên 24/40, nhưng làm hỏng 4 bài mà `v0` đã làm đúng. Ngưỡng đã khóa chỉ cho phép 2 bài hồi quy. Không có hồi quy trên bài `protected` hay lỗi nghiêm trọng, và mức tăng token nằm trong giới hạn 20%. |
| So dự đoán với số đo | Dự đoán tỷ lệ đạt tăng 7,5 điểm phần trăm, tương ứng tăng ròng 3 bài. Thực tế tăng 10 điểm phần trăm, cao hơn dự đoán 2,5 điểm. Dự đoán token tăng 6,5% dựa trên độ dài câu thêm và mức dùng token của `v0` trên dev. Thực tế tăng 6,16%, thấp hơn dự đoán khoảng 0,34 điểm phần trăm. |
| Các bài đổi kết quả | Có 8 bài cải thiện. Bốn bài thuộc `chunk` với lỗi `edge_empty`, bốn bài còn lại thuộc `normalize_name`, `paginate`, `parse_ts` và `round_money`. Có 4 bài hồi quy. `val-paginate-5fb5a41903` và `val-paginate-f342dc4d55` trượt ở `edge_bounds`. `val-parse-ts-10e8fa469a` trượt ở `edge_tz`, và `val-merge-config-49cb7a0c98` trượt ở `edge_none`. Thay đổi có ích cho nhóm `chunk`, còn hồi quy xuất hiện ở ba nhóm khác. |
| Hạn chế của val | Chỉ có 40 cặp và khoảng tin cậy 90% từ −5 đến +25 điểm phần trăm, nên mức tăng còn bất định. Đây là một lượt mock. Nếu thử nhiều ứng viên và chọn bản có điểm val cao nhất, điểm của bản đó có thể cao do may mắn trên chính tập val. |
| So sánh với held-out | **CHƯA ĐO.** Cần đo cả `v0` và ứng viên đã khóa trên cùng tập held-out, sau đó so mức tăng và số bài hồi quy với kết quả val. |
| Bước tiếp theo | Giữ `v0` ở trạng thái `ACTIVE`. Diễn tập rollback đã đạt smoke 3/3, khôi phục đúng state và chặn snapshot không tương thích. Ở vòng mới, dùng dev để kiểm tra cách giới hạn chỉ dẫn vào nhóm `chunk`, rồi khóa ứng viên trước khi đánh giá trên tập độc lập. |
