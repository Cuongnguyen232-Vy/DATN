# CHƯƠNG 1. TỔNG QUAN VỀ BÀI TOÁN

*Chương 1 giới thiệu bối cảnh bài toán giao dịch tài chính, mô hình hệ thống hỗ trợ ra quyết định (DSS) và giải thích các thuật ngữ tài chính dưới góc nhìn Công nghệ thông tin. Tiếp đó, chương này trình bày các phương pháp tiếp cận hiện nay, chỉ ra các thách thức kỹ thuật cốt lõi, xác định mục tiêu, nhiệm vụ nghiên cứu và bố cục tổng thể của đồ án.*

---

## 1.1 Đặt vấn đề

### 1.1.1 Bối cảnh thực tế
Quá trình số hóa tài chính (FinTech) đã thúc đẩy mạnh mẽ giao dịch định lượng (Quantitative Trading) và giao dịch thuật toán (Algorithmic Trading) trên các thị trường toàn cầu như cặp tỷ giá Vàng/Đô la Mỹ (**XAU/USD**), vốn hoạt động liên tục 24/5 với đặc trưng là dữ liệu chuỗi thời gian biến động phức tạp từng giây [1].

### 1.1.2 Khó khăn trong giao dịch thủ công
Giao dịch thủ công trên thị trường Vàng gặp 3 hạn chế lớn:
1. **Tâm lý giao dịch:** Nhà đầu tư cá nhân dễ bị chi phối bởi cảm xúc, dẫn đến tâm lý sợ bỏ lỡ (FOMO), cắt lỗ vội vàng hoặc nhồi lệnh thiếu kỷ luật.
2. **Giới hạn thời gian và tốc độ:** Con người không thể giám sát biểu đồ và xử lý tin tức kinh tế liên tục 24/5.
3. **Biến động mạnh từ tin vĩ mô:** Lãi suất FED, lạm phát CPI hay báo cáo việc làm Non-Farm có thể khiến giá vàng đảo chiều hàng chục USD chỉ trong vài phút.

### 1.1.3 Mô hình hệ thống hỗ trợ ra quyết định (DSS)
Để giải quyết các khó khăn trên, đề tài áp dụng mô hình **Hệ thống hỗ trợ ra quyết định (Decision Support System - DSS)** gồm 4 phân hệ phối hợp chặt chẽ (Dữ liệu, Mô hình AI, Quy tắc rủi ro và Giao diện tương tác), minh họa trực quan trên Hình 1.1:

![Hình 1.1: Mô hình Hệ thống hỗ trợ ra quyết định giao dịch VQuant 360 gồm 4 phân hệ](hinh_anh/hinh_1_1_dss_model.png)

Qua Hình 1.1, nhà giao dịch đóng vai trò trung tâm tiếp nhận trực tiếp kết quả phân tích từ lõi AI (24 đặc trưng dừng, mô hình dự báo, KNN, tin tức NLP/LLM), vận hành thực thi tốc độ cao trên **MetaTrader 5** (có lưới DCA theo ATR và cắt lỗ `DD Cutoff`) đồng thời giám sát từ xa qua Web Portal và Telegram. Từ đó, đề tài được xác định là: **"Xây dựng hệ thống hỗ trợ ra quyết định giao dịch tài chính sử dụng dữ liệu chuỗi thời gian"**.

### 1.1.4 Các khái niệm cơ bản
Để giúp người đọc dễ dàng tiếp cận nội dung chuyên môn, Bảng 1.1 giải thích các thuật ngữ nghiệp vụ tài chính dưới góc nhìn kỹ thuật Công nghệ thông tin:

**Bảng 1.1: Diễn giải các khái niệm tài chính dưới góc nhìn công nghệ thông tin**

| Thuật ngữ nghiệp vụ | Ý nghĩa trong tài chính | Bản chất kỹ thuật trong hệ thống phần mềm |
| :--- | :--- | :--- |
| **XAU/USD** | Cặp tỷ giá Vàng giao ngay định giá bằng USD. | **Đối tượng dữ liệu chuỗi thời gian (Time-series)** cần thu thập, xử lý và dự báo xu hướng. |
| **Nến Nhật (OHLCV)** | Dạng biểu diễn biến động giá trong một khoảng thời gian cố định. | **Bản ghi dữ liệu (Data Record)** gồm 5 trường số thực: Mở cửa (Open), Cao nhất (High), Thấp nhất (Low), Đóng cửa (Close) và Khối lượng (Volume). |
| **Khung H4** | Chu kỳ thời gian 4 giờ cho mỗi cây nến. | **Bước lấy mẫu thời gian (Sampling Rate)**: Cứ mỗi 4 giờ, hệ thống tạo một mẫu dữ liệu mới để đưa vào mô hình AI suy luận. |
| **Pips / Points** | Đơn vị đo biến động giá nhỏ nhất. | **Đơn vị lượng tử hóa độ dịch chuyển số học** (1 USD tương đương 100 points trên bảng giá 2 số lẻ, hoặc 1.000 points trên bảng giá 3 số lẻ của tài khoản Exness). |
| **DCA (Trung bình giá)** | Chiến thuật mở thêm lệnh khi giá tạm thời đi ngược hướng dự đoán. | **Thuật toán tối ưu hóa điểm hòa vốn (Break-even)**: Tự động tính giá vốn bình quân gia quyền theo ma trận chu kỳ – tầng lưới để chốt lời chung cả rổ lệnh khi giá hồi phục. |
| **Tài khoản Hedge & Khóa chiều AI** | Cơ chế quản lý độc lập hai giỏ lệnh Mua và Bán song song trên cùng một tài sản. | **Kiến trúc quản lý vị thế hai chiều độc lập**: Cho phép chọn chế độ `BUY & SELL`, `ONLY BUY` hoặc `ONLY SELL` và tự động khóa chiều ngược lại theo tín hiệu lọc của AI (`AI Filter`). |
| **Drawdown & Ngắt mạch cắt lỗ** | Tỷ lệ phần trăm sụt giảm vốn ròng so với số dư tài khoản. | **Chốt chặn an toàn cứng (`DD Cutoff`)**: Khi mức sụt giảm chạm ngưỡng giới hạn (20% – 35%), hệ thống kích hoạt đóng đồng loạt bất đồng bộ toàn bộ vị thế để bảo toàn vốn. |
| **Tin đỏ (Tin tức vĩ mô mạnh)** | Các sự kiện kinh tế quan trọng theo lịch định kỳ (lãi suất FED, chỉ số CPI, Non-Farm). | **Sự kiện ngoại sinh (External Interrupts)**: Hệ thống tự động phát hiện qua luồng tin tức để bật lá chắn `News Shield` tạm dừng mở lệnh mới và đẩy cảnh báo về Telegram. |
| **MetaTrader 5 (MT5) & MQL5** | Nền tảng giao dịch tài chính và ngôn ngữ lập trình hướng đối tượng chuyên dụng. | **Môi trường thực thi lệnh thời gian thực có độ trễ thấp (Execution Engine)**, vận hành Robot viết bằng MQL5 (cú pháp tương tự C++) kèm bảng Dashboard ngay trên biểu đồ. |
| **IPC & MT5 Gateway** | Cơ chế kết nối và truyền lệnh giữa lõi AI và nền tảng giao dịch. | **Cầu nối đa phương thức** giữa Python và MetaTrader 5: truyền tín hiệu qua tệp nguyên tử trong thư mục dùng chung, kết nối trực tiếp qua Python API cục bộ và cầu nối HTTP từ xa. |

---

## 1.2 Các phương pháp tiếp cận

Có 3 hướng tiếp cận chính cho bài toán phân tích và giao dịch tài chính:
1. **Phân tích kỹ thuật (Rule-based EA):** Dùng các chỉ báo trễ (RSI, MACD, EMA, ATR, Bollinger Bands) với ngưỡng cứng — dễ phát tín hiệu giả khi thị trường đi ngang và không tự thích nghi khi đổi pha.
2. **Phân tích cơ bản và tin tức (NLP):** Đánh giá tác động của lãi suất FED, CPI, Non-Farm và địa chính trị lên XAU/USD; tự động hóa chấm điểm cảm xúc thời gian thực bằng FinBERT [4] và VADER [5].
3. **Học máy, Học sâu và Kiến trúc lai (Hybrid AI):** Kết hợp mạng học sâu (`CNN-BiGRU-Attention` / `Temporal Ensemble`), so khớp quỹ đạo `KNN Cosine`, màng lọc tin tức NLP và Robot thực thi MQL5 trên MetaTrader 5. Bảng 1.2 đối chiếu trực tiếp hai cách tiếp cận:

**Bảng 1.2: So sánh phương pháp truyền thống và phương pháp đề xuất**

| Tiêu chí | Phương pháp truyền thống (Rule-based EA) | Hệ thống đề xuất (VQuant AI) |
| :--- | :--- | :--- |
| **Cơ chế ra quyết định** | Dựa trên ngưỡng cố định (RSI > 70, MACD cắt qua 0) | Học quy luật phi tuyến từ 24 đặc trưng dừng nhân quả, SuperTrend và trợ lý LLM |
| **Khả năng thích ứng** | Cố định, khó thích nghi khi thị trường đổi pha | Có thể huấn luyện lại theo yêu cầu trên dữ liệu mới; chưa có cơ chế học trực tuyến |
| **Độ trễ tín hiệu** | Chỉ báo trễ, nhiều tín hiệu giả khi thị trường đi ngang | Kết hợp trích xuất mẫu nến (CNN) và bắt nhịp xu hướng (BiGRU) |
| **Phản ứng trước tin tức** | Không đọc được tin, dễ rủi ro khi có tin mạnh | Tự động quét lịch kinh tế và tạm dừng giao dịch khi có tin đỏ |
| **Quản trị rủi ro** | Đặt cắt lỗ cố định hoặc nhồi lệnh cố định rủi ro cao | Ma trận lưới DCA 6 tầng co giãn theo ATR, khóa chiều AI và ngắt mạch cắt lỗ Drawdown tự động |
| **Tính tự động và kỷ luật** | Phụ thuộc vào sự can thiệp thủ công của người dùng | Tự động hóa hoàn toàn, hỗ trợ giám sát từ xa qua Telegram |

---

## 1.3 Các thách thức kỹ thuật

1. **Dữ liệu tài chính phi dừng và nhiễu cao:** Tỷ lệ tín hiệu trên nhiễu thấp khiến mô hình dễ quá khớp (Overfitting), đòi hỏi bộ đặc trưng dừng nhân quả, điều chuẩn (`Dropout`, `BatchNorm`) và gán nhãn `Triple-Barrier` theo ATR.
2. **Biến động đột biến từ tin tức vĩ mô:** Cần luồng tự động quét lịch kinh tế và kích hoạt lá chắn `News Shield` trước các khung giờ nhạy cảm.
3. **Tích hợp liên nền tảng Python – MetaTrader 5:** Cần cầu nối nguyên tử độ trễ thấp (`IPC` / `MT5 API`) có cơ chế phòng vệ `Watchdog 4 giờ` khi mất kết nối.
4. **Quản trị vốn và kiểm soát rủi ro:** Không mô hình nào chính xác 100%, nên bắt buộc phải có ma trận lưới DCA có trần khối lượng (`Volume Cap`), giãn lưới theo `ATR Regime`, khóa chiều AI và cắt lỗ khẩn cấp `DD Cutoff`.

---

## 1.4 Mục tiêu và nhiệm vụ nghiên cứu

### 1.4.1 Mục tiêu tổng quát
Nghiên cứu ứng dụng các mô hình học sâu và xử lý ngôn ngữ tự nhiên trong bài toán phân tích chuỗi thời gian tài chính. Thiết kế và cài đặt thực nghiệm **Hệ thống hỗ trợ ra quyết định giao dịch tài chính (VQuant)** cho cặp tỷ giá XAU/USD; kết hợp mô hình AI dự báo xu hướng, màng lọc tin tức kinh tế thời gian thực, Robot giao dịch tự động trên MetaTrader 5 và kênh giám sát qua Telegram.

### 1.4.2 Nhiệm vụ cụ thể
1. **Nghiên cứu lý thuyết:** 24 đặc trưng dừng nhân quả, chỉ báo `SuperTrend`, mạng `CNN-BiGRU-Attention`, `KNN Pattern Matching`, xử lý ngôn ngữ tự nhiên (`FinBERT/VADER`, LLM) và quản trị vốn lưới DCA trên MetaTrader 5.
2. **Xây dựng dữ liệu & Lõi AI (Python):** Thu thập nến XAU/USD, gán nhãn `Triple-Barrier`, huấn luyện chống rò rỉ (`Purged Split`), tích hợp màng lọc tin tức `News Shield` và cơ sở dữ liệu SQLite (10 bảng).
3. **Phát triển tầng thực thi MT5, Web giám sát & Telegram:** Lập trình Robot MQL5 hướng đối tượng (7 phân hệ, Dashboard trên chart, 9 nhóm tham số `Inputs`), cổng giám sát Web FastAPI (`Backtest Lab`, `Paper Broker`, `LLM Analyst`) và kênh cảnh báo Telegram Bot.
4. **Thực nghiệm & Đánh giá:** Đánh giá Out-of-Sample mô hình AI, kiểm thử lịch sử trên `MT5 Strategy Tester` (100% tick) và `Backtest Lab`, vận hành Forward Test trên tài khoản Demo Exness.

### 1.4.3 Kết quả dự kiến
- Báo cáo Khóa luận tốt nghiệp hoàn chỉnh theo quy chuẩn PTIT.
- Lõi AI dự báo xu hướng, màng lọc tin tức vĩ mô, trợ lý LLM và bộ trọng số đã huấn luyện.
- Robot giao dịch MQL5 OOP (7 phân hệ, Dashboard tương tác trên MetaTrader 5) cùng tầng kết nối đa cổng MT5.
- Cổng giám sát Web Portal (`FastAPI + SQLite`) và kênh Telegram Bot cảnh báo tự động.

---

## 1.5 Bố cục đồ án

Nội dung đồ án được tổ chức thành **3 chương** chính:

- **Chương 1 (Tổng quan về bài toán):** Trình bày bối cảnh thực tế, mô hình hệ thống hỗ trợ ra quyết định (DSS), các khái niệm cơ bản, các phương pháp tiếp cận hiện nay, các thách thức kỹ thuật, mục tiêu nghiên cứu và bố cục đồ án.
- **Chương 2 (Cơ sở lý thuyết và công nghệ áp dụng):** Trình bày cơ sở toán học của 24 đặc trưng dừng nhân quả và chỉ báo SuperTrend, kiến trúc mô hình học sâu (`CNN-BiGRU-Attention`), thuật toán so khớp mẫu hình, mô hình xử lý ngôn ngữ tự nhiên (`FinBERT/VADER` và LLM), kiến trúc Web FastAPI/SQLite, nền tảng MetaTrader 5 và nguyên lý quản lý vốn ma trận DCA.
- **Chương 3 (Phân tích, thiết kế, cài đặt và đánh giá hệ thống VQuant):** Trình bày phân tích yêu cầu, thiết kế UML và cơ sở dữ liệu SQLite, cài đặt chi tiết các phân hệ (Lõi AI Python, Web Portal, Multi-MT5 Gateway, Robot MQL5 OOP, Telegram Bot), kết quả thực nghiệm huấn luyện, kiểm thử Backtesting, vận hành thực tế và kết luận hướng phát triển.

---

## 1.6 Kết luận chương 1

Trong Chương 1, đồ án đã trình bày bối cảnh thực tế và lý do chọn đề tài; giải thích rõ các thuật ngữ nghiệp vụ tài chính dưới góc nhìn Công nghệ thông tin; phân tích ưu nhược điểm của các phương pháp phân tích kỹ thuật, phân tích cơ bản và phương pháp học máy. Chương này cũng đã xác định 4 thách thức kỹ thuật chính, mục tiêu nghiên cứu, các nhiệm vụ cụ thể cùng cấu trúc 3 chương của đồ án.

Trên cơ sở đó, **Chương 2** tiếp theo sẽ đi sâu vào **Cơ sở lý thuyết và công nghệ áp dụng**, trình bày chi tiết nền tảng toán học của mô hình học sâu, màng lọc tin tức NLP, nền tảng MetaTrader 5 và thuật toán quản lý vốn.
