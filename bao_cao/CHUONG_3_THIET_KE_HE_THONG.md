# CHƯƠNG 3. PHÂN TÍCH, THIẾT KẾ, CÀI ĐẶT VÀ ĐÁNH GIÁ HỆ THỐNG VQUANT

*Trong chương này, đồ án trình bày toàn bộ quá trình phân tích yêu cầu, thiết kế kiến trúc phần mềm, thiết kế cơ sở dữ liệu quan hệ, cài đặt chi tiết các phân hệ mã nguồn và đánh giá thực nghiệm hệ thống hỗ trợ ra quyết định giao dịch tài chính VQuant 360 trên cặp tài sản Vàng giao ngay (XAU/USD). Nội dung bám sát mã nguồn triển khai thực tế bằng Python (FastAPI, SQLite, Machine Learning/Deep Learning, LLM), MQL5 (MetaTrader 5 OOP) và Telegram Bot, đồng thời tổng kết kết quả nghiên cứu cùng hướng phát triển của toàn đồ án.*

---

## 3.1 Phân tích yêu cầu và Kiến trúc tổng thể hệ thống

### 3.1.1 Các tác nhân của hệ thống (Actors)
Hệ thống VQuant tương tác với **6 tác nhân**: (1) **Quản trị viên / Nhà giao dịch (Admin/Trader)** vận hành MT5, cấu hình rủi ro, kiểm thử và bật/tắt tự động; (2) **Người xem (Viewer)** có quyền chỉ đọc biểu đồ và nhật ký; (3) **MetaTrader 5 (Broker)** cung cấp luồng giá OHLCV và khớp lệnh; (4) **Nguồn tin tức** (`ForexFactory`, `Finnhub`) cung cấp dữ liệu tin và lịch kinh tế; (5) **Nhà cung cấp LLM API** phục vụ tư vấn; (6) **Telegram Bot API** đẩy cảnh báo 24/7 và nhận lệnh điều khiển từ xa.

### 3.1.2 Yêu cầu chức năng và phi chức năng
- **Yêu cầu chức năng:** (1) Xác thực đăng nhập và phân quyền `ADMIN/VIEWER` trên SQLite; (2) Nạp nến đa khung và hiển thị biểu đồ `SuperTrend`, `EMA`, nhật ký kiểm toán AI; (3) Dự báo AI đa tầng (24 đặc trưng dừng, KNN, NLP) kèm trợ lý `LLM Analyst`; (4) Kiểm thử chiến lược trên `MT5 Strategy Tester` và `Backtest Lab` (5 chiến lược, có phí thực tế); (5) Quản lý đa cổng `Multi-MT5` (`LOCAL_MT5`, `HTTP_BRIDGE`); (6) Thực thi 3 kênh (`MT5_IPC` Robot MQL5 OOP, `MT5_GATEWAY`, `Paper Broker`); (7) Cảnh báo sớm tin Đỏ và khớp lệnh qua Telegram.
- **Yêu cầu phi chức năng:** Yêu cầu tính nhân quả và chuẩn hóa tương đối (không dùng giá tuyệt đối, không rò rỉ tương lai); mục tiêu suy luận AI dưới 50 ms (chưa đo đầy đủ độ trễ đầu cuối); đồng bộ MT5 chu kỳ 2 giây; bảo vệ an toàn bằng `Watchdog 4 giờ` và cắt lỗ `DD Cutoff`.

---

### 3.1.3 Kiến trúc tổng thể hệ thống VQuant 360

Hệ sinh thái VQuant được thiết kế theo mô hình **Kiến trúc đa tầng phân tách (Multi-Tier Modular Architecture)**, kết nối thông suốt giữa nền tảng Web quản trị trung tâm, lõi AI Python, cơ sở dữ liệu SQLite và tầng thực thi MetaTrader 5:

![Hình 3.1: Sơ đồ kiến trúc tổng thể hệ thống VQuant 360](hinh_anh/system_architecture_diagram.png)

Trên Hình 3.1, hệ sinh thái VQuant 360 được tổ chức trực quan thành **5 khối chức năng liên kết chặt chẽ**: **(1) AI Engine (Python)** trích xuất 24 đặc trưng dừng, chạy mạng nơ-ron/tổ hợp học máy và trợ lý LLM; **(2) MetaTrader 5 (MQL5 OOP)** trực tiếp chạy Robot lưới DCA co giãn theo ATR trên biểu đồ nến, kết nối hai chiều với lõi AI qua cầu nối `IPC & MT5 API`; **(3) FastAPI Web Portal** kết nối qua `REST API` cung cấp giao diện giám sát, `Backtest Lab` và cơ sở dữ liệu `SQLite` (10 bảng); **(4) Telegram Bot** phát cảnh báo thời gian thực; và **(5) Exness Broker** cung cấp nguồn giá thị trường và khớp lệnh thực tế.

---

## 3.2 Phân tích thiết kế hệ thống (UML và Cơ sở dữ liệu)

### 3.2.1 Biểu đồ Use Case tổng quan

Sơ đồ Use Case tổng quan thể hiện ranh giới hệ thống VQuant cùng toàn bộ tương tác giữa các tác nhân bên ngoài (Quản trị viên/Nhà giao dịch, Người xem, MetaTrader 5, Nguồn tin tức, LLM API, Telegram) với 9 mục tiêu người dùng, bao quát 7 nhóm yêu cầu chức năng của hệ thống.

![Hình 3.2: Biểu đồ Use Case tổng quan hệ thống VQuant 360](hinh_anh/uml_verified/01_usecase_tong_quan.png)

---

### 3.2.2 Thiết kế Cơ sở dữ liệu (SQLite)

Để đảm bảo tính bền vững dữ liệu, hỗ trợ đăng nhập phân quyền và cho phép kiểm toán toàn bộ quyết định giao dịch mà không cần cài đặt máy chủ cơ sở dữ liệu nặng, hệ thống sử dụng cơ sở dữ liệu quan hệ **SQLite** gồm **10 bảng nghiệp vụ** được mô tả theo cấu trúc triển khai hiện tại. ERD là sơ đồ dữ liệu vật lý, không phải một loại biểu đồ UML. Khóa ngoại duy nhất được khai báo là `sessions.user_id → users.id`; các bảng Paper chưa có `account_id` hoặc khóa ngoại liên kết tài khoản–vị thế. Hình lược bớt thuộc tính để dễ đọc.

![Hình 3.3: Biểu đồ quan hệ thực thể (ERD) cơ sở dữ liệu SQLite hệ thống VQuant 360](hinh_anh/uml_verified/02_erd_sqlite.png)

**Bảng 3.1: Đặc tả các bảng trong cơ sở dữ liệu SQLite của hệ thống VQuant**

| STT | Tên bảng | Khóa chính (PK) | Khóa ngoại / Ràng buộc | Vai trò lưu trữ trong hệ thống |
| :---: | :--- | :--- | :--- | :--- |
| 1 | `users` | `id` (TEXT) | `username` (UNIQUE) | Lưu tài khoản đăng nhập Web Portal, mã băm mật khẩu (`password_hash`) và vai trò (`ADMIN` / `VIEWER`). |
| 2 | `sessions` | `token` (TEXT) | `user_id` → `users(id)` | Quản lý phiên đăng nhập theo cookie và thời điểm hết hạn (`expires_at`). |
| 3 | `app_settings` | `key` (TEXT) | — | Lưu cấu hình động dạng JSON (`risk_config`, khóa API tin tức, tham số hệ thống). |
| 4 | `mt5_gateways` | `id` (TEXT) | — | Quản lý danh sách cổng kết nối MT5 (`LOCAL_MT5` hoặc `HTTP_BRIDGE`), trạng thái kết nối và số dư gần nhất. |
| 5 | `ai_providers` | `id` (TEXT) | — | Lưu danh sách nhà cung cấp LLM (Base URL, API Key, model đang kích hoạt, `temperature`, `max_tokens`). |
| 6 | `telegram_channels` | `id` (TEXT) | — | Lưu cấu hình các kênh Telegram (`bot_token`, `chat_id`) và cờ bật/tắt cảnh báo tín hiệu, lệnh, tin tức. |
| 7 | `paper_accounts` | `id` (TEXT) | — | Lưu thông tin tài khoản giả lập Paper Broker (vốn ban đầu, số dư hiện tại, bộ đếm ticket). |
| 8 | `paper_positions` | `ticket` (INT) | — | Lưu các vị thế đang mở trên Paper Broker (chiều, lot, giá mở, TP/SL, độ tin cậy AI). |
| 9 | `paper_closed_trades` | `id` (INT AI) | — | Sổ cái lịch sử toàn bộ giao dịch đã đóng trên Paper Broker phục vụ tính Win Rate và lợi nhuận thực nhận. |
| 10 | `signal_logs` | `id` (INT AI) | — | Nhật ký kiểm toán các tín hiệu AI (`timestamp`, `price`, `prev_signal`, `new_signal`, xác suất 3 lớp, lý do định lượng). |

---

### 3.2.3 Các module chức năng của hệ thống

Theo đúng chuẩn thiết kế hướng đối tượng, bốn module nghiệp vụ trọng tâm của hệ thống được trình bày nhất quán theo cấu trúc ba phần: **(a) Use Case**, **(b) Kịch bản** và **(c) Biểu đồ tuần tự**.

#### 1. Module Đăng nhập và Quản lý cổng kết nối MT5

##### a. Use Case

![Hình 3.4: Use Case module Đăng nhập và Quản lý cổng kết nối MT5](hinh_anh/uml_verified/03_uc_module1_auth_mt5.png)

##### b. Kịch bản

**Bảng 3.2: Kịch bản module Đăng nhập và Quản lý cổng kết nối MT5**

| Trường thông tin | Mô tả chi tiết |
| :--- | :--- |
| **Tên usecase** | Đăng nhập và Kết nối cổng MetaTrader 5 |
| **Actor** | Admin và Viewer cùng được đăng nhập; chỉ Admin quản lý người dùng và gateway. MetaTrader 5 Terminal tham gia kiểm tra kết nối. |
| **Tiền điều kiện** | Người dùng mở Web Portal; dịch vụ FastAPI và cơ sở dữ liệu SQLite đang hoạt động. |
| **Hậu điều kiện** | Đăng nhập thành công tạo phiên với vai trò thực tế trong `users`. Kiểm tra gateway là thao tác riêng của Admin, có thể thành công hoặc ghi nhận lỗi. |
| **Kịch bản** | 1. Người dùng truy cập Web Portal và mở trang đăng nhập.<br>2. Người dùng nhập tên đăng nhập (`username`) và mật khẩu (`password`).<br>3. Hệ thống xác thực thông tin qua phân hệ quản lý xác thực đối chiếu với bảng `users`.<br>4. Hệ thống tạo phiên làm việc (`session_token`) lưu vào bảng `sessions` và chuyển hướng về trang chính.<br>5. Nếu có quyền Admin, người dùng mở tab `MT5 Gateways`, khai báo thông số cổng (`LOCAL_MT5` hoặc `HTTP_BRIDGE`) và nhấn lưu.<br>6. Người dùng nhấn nút `Test Connect` trên thẻ Gateway vừa cấu hình.<br>7. Bộ quản lý cổng kết nối (`MT5GatewayManager`) gọi trình khách kết nối trực tiếp hoặc qua cầu nối HTTP tới MetaTrader 5.<br>8. Hệ thống lấy thông tin tài khoản (`login`, `server`, `balance`, `equity`), lưu trạng thái `Connected` vào bảng `mt5_gateways` và hiển thị lên màn hình. |
| **Ngoại lệ** | 3.1 Thông tin đăng nhập không hợp lệ<br>    3.1.1 Hệ thống trả mã lỗi xác thực và thông báo sai tài khoản hoặc mật khẩu<br>    3.1.2 Người dùng nhập lại thông tin đăng nhập<br>7.1 Không kết nối được tới phần mềm MetaTrader 5<br>    7.1.1 Hệ thống ghi nhận lỗi vào cột `last_error` của bảng `mt5_gateways`<br>    7.1.2 Hệ thống hiển thị cảnh báo lỗi kết nối và chặn mở lệnh mới khi chưa xác minh được vị thế; không tự đổi sang Paper |

##### c. Biểu đồ tuần tự

![Hình 3.5: Biểu đồ tuần tự module Đăng nhập và Kết nối cổng MT5](hinh_anh/uml_verified/04_seq_module1_auth_mt5.png)

---

#### 2. Module Phân tích thị trường, Dự báo AI và Tư vấn LLM

##### a. Use Case

![Hình 3.6: Use Case module Phân tích thị trường, Dự báo AI và Tư vấn LLM](hinh_anh/uml_verified/05_uc_module2_ai_analyst.png)

##### b. Kịch bản

**Bảng 3.3: Kịch bản module Phân tích thị trường, Dự báo AI và Tư vấn LLM**

| Trường thông tin | Mô tả chi tiết |
| :--- | :--- |
| **Tên usecase** | Phân tích thị trường, Dự báo xu hướng AI và Tư vấn LLM |
| **Actor** | Admin chạy dự báo và hỏi đáp LLM; Viewer xem biểu đồ và nhật ký. MT5, nguồn tin và LLM API cung cấp dữ liệu tương ứng. |
| **Tiền điều kiện** | Yêu cầu chạy dự báo cần quyền Admin; bộ trọng số, metadata và `RobustScaler` hợp lệ; có đủ nến H4 đã đóng cho đặc trưng và cửa sổ suy luận. |
| **Hậu điều kiện** | Kết quả phân tích được trả về và ghi JSONL; `signal_logs` chỉ thêm khi tín hiệu thay đổi. Phân tích trên Web không ghi tệp tín hiệu MT5. LLM là yêu cầu độc lập. |
| **Kịch bản** | 1. Người dùng mở tab `XAU/USD Desk` và nhấn nút `Run AI Cycle` (hoặc tiến trình nền tự kích hoạt).<br>2. Phân hệ thu thập dữ liệu yêu cầu 160 nến H4 đã đóng cửa (`closed_only=True`).<br>3. `FeatureEngine` tính toán 24 đặc trưng dừng nhân quả và chuẩn hóa qua `RobustScaler`.<br>4. Mô hình ML/DL dự báo xác suất 3 lớp (`HOLD`, `BUY`, `SELL`); `PatternMatcher` tìm Top 5 mẫu hình 50 nến quá khứ tương đồng nhất để tính `pattern_bias`.<br>5. `HFTNewsStreamer` trả về điểm cảm xúc tin tức vĩ mô và trạng thái chặn tin đỏ (`is_news_blocked`).<br>6. `AIEngine` tổng hợp Ensemble, lọc qua `Decision Gate`, tạo lý do định lượng, gọi `IPCBridge.record_inference` để ghi kiểm toán, không phát IPC (`dispatch_ipc=False`). Việc phát tín hiệu giao dịch chỉ diễn ra ở luồng thực thi đã được duyệt rủi ro.<br>7. Hệ thống hiển thị tín hiệu, mũi tên `BUY/SELL` trên biểu đồ và bảng Nhật ký kiểm toán.<br>8. Người dùng nhập câu hỏi tiếng Việt tại khung `Live XAUUSD AI Analyst` và nhấn `Phân tích`.<br>9. `LLMAnalyst` gửi bối cảnh giá, RSI, MACD, SuperTrend tới API LLM và trả về phân tích kèm vùng Hỗ trợ/Kháng cự. |
| **Ngoại lệ** | 5.1 Phát hiện bão tin tức kinh tế mạnh (`is_news_blocked = True`)<br>    5.1.1 Hệ thống triệt tiêu xác suất mua/bán và ép tín hiệu về `NEUTRAL`<br>    5.1.2 Kết quả ghi rõ lý do chặn; nhật ký SQLite được thêm nếu tín hiệu thay đổi<br>9.1 Chưa cấu hình API Key LLM hoặc API bên ngoài quá thời gian chờ<br>    9.1.1 Hệ thống tự động chuyển sang bộ phân tích định lượng nội bộ (`Local Quant Fallback`)<br>    9.1.2 Giao diện vẫn hiển thị nhận định kỹ thuật mà không bị treo |

##### c. Biểu đồ tuần tự

![Hình 3.7: Biểu đồ tuần tự module Phân tích thị trường, Dự báo AI và Tư vấn LLM](hinh_anh/uml_verified/06_seq_module2_ai_analyst.png)

---

#### 3. Module Kiểm thử chiến lược lịch sử (Backtest Lab)

##### a. Use Case

![Hình 3.8: Use Case module Kiểm thử chiến lược lịch sử Backtest Lab](hinh_anh/uml_verified/07_uc_module3_backtest.png)

##### b. Kịch bản

**Bảng 3.4: Kịch bản module Kiểm thử chiến lược lịch sử (Backtest Lab)**

| Trường thông tin | Mô tả chi tiết |
| :--- | :--- |
| **Tên usecase** | Kiểm thử chiến lược lịch sử và đối chiếu chiến lược |
| **Actor** | Admin chạy mô phỏng; MetaTrader 5 là nguồn dữ liệu tùy chọn, có thể thay bằng CSV cục bộ. |
| **Tiền điều kiện** | Người dùng đăng nhập với quyền Admin; dữ liệu nến lịch sử đã sẵn sàng. Chiến lược có AI cần mô hình hợp lệ; chế độ ngoài mẫu cần mốc `oos_available_from` trong metadata. |
| **Hậu điều kiện** | Hệ thống trả về bộ chỉ số tài chính, đường cong Equity/Balance, bảng Monthly PnL và sổ lệnh chi tiết. |
| **Kịch bản** | 1. Người dùng chọn tab `Backtest Lab`.<br>2. Người dùng chọn chiến lược (`SuperTrend + AI`, `SuperTrend Pure`, `EMA 21/89`, `AI Signal Pure` hoặc `2D Grid DCA`), khung nến, số vốn ban đầu, phí Spread/Commission/Swap và kích thước lot.<br>3. Người dùng nhấn nút `Run Backtest` (hoặc `Compare A/B` trên giao diện; backend đối chiếu ba chiến lược SuperTrend, SuperTrend + AI và EMA 21/89).<br>4. Phân hệ kiểm thử khởi tạo `QuantBacktester` và nạp dữ liệu nến lịch sử theo đúng thứ tự thời gian.<br>5. Chỉ với chiến lược có AI, `Strategy.prepare` sử dụng `_AISignalMixin` để chạy suy luận hàng loạt trên khung H4 và chiếu nhân quả (`merge_asof` +4 giờ) xuống khung thực thi.<br>6. Bộ mô phỏng duyệt từng nến, thực hiện mở/đóng lệnh, trừ phí giao dịch và kiểm tra chốt chặn `DD Cutoff`.<br>7. Các hàm thống kê tổng hợp `Net Return`, `Win Rate`, `Profit Factor`, `Max Drawdown`, `Sharpe`, `Sortino`, `Calmar` và bảng `Monthly PnL`.<br>8. API gọi `generate_html_report` từ kết quả mô phỏng; giao diện hiển thị biểu đồ, sổ lệnh và liên kết báo cáo. Nếu không có mốc ngoài mẫu hoặc không đủ dữ liệu sau mốc, hệ thống từ chối, không tự dùng lại tập huấn luyện. |
| **Ngoại lệ** | 4.1 Dữ liệu lịch sử trống hoặc không đủ số nến khởi động (`warmup`)<br>    4.1.1 Hệ thống dừng mô phỏng và trả thông báo thiếu dữ liệu<br>    4.1.2 Người dùng chuyển nguồn dữ liệu sang `Local XAUUSD CSV Cache` và chạy lại |

##### c. Biểu đồ tuần tự

![Hình 3.9: Biểu đồ tuần tự module Kiểm thử chiến lược lịch sử Backtest Lab](hinh_anh/uml_verified/08_seq_module3_backtest.png)

---

#### 4. Module Đặt lệnh, Giao dịch tự động và Quản trị rủi ro (AI Trade Desk)

##### a. Use Case

![Hình 3.10: Use Case module Đặt lệnh và Giao dịch tự động AI Trade Desk](hinh_anh/uml_verified/09_uc_module4_trading.png)

##### b. Kịch bản

**Bảng 3.5: Kịch bản module Đặt lệnh và Giao dịch tự động (AI Trade Desk)**

| Trường thông tin | Mô tả chi tiết |
| :--- | :--- |
| **Tên usecase** | Đặt lệnh thủ công và Vận hành giao dịch tự động có kiểm soát rủi ro |
| **Actor** | Quản trị viên (Admin), MetaTrader 5 / Paper Broker, Nền tảng Telegram |
| **Tiền điều kiện** | Người dùng đăng nhập với quyền `ADMIN`; cấu hình rủi ro `risk_config` đã lưu trong SQLite. |
| **Hậu điều kiện** | Paper cập nhật vị thế mô phỏng; MT5 Gateway trả kết quả thực thi hoặc lỗi; MT5 IPC chỉ trả `SIGNAL_DISPATCHED`, `fill_confirmed=False`. Việc gửi tín hiệu không xác nhận khớp lệnh. |
| **Kịch bản** | 1. Người dùng mở tab `AI Trade Desk`, thiết lập tham số tại khung `Risk & Multi-MT5 Routing` và nhấn `Save Config`.<br>2. Hệ thống lưu cấu hình vào `app_settings`; từ chối thay đổi tuyến thực thi khi Auto đang bật hoặc còn vị thế mở.<br>3. Để đặt lệnh tay: người dùng chọn lot, kênh thực thi và nhấn `BUY XAU/USD` hoặc `SELL XAU/USD`.<br>4. Để chạy tự động: người dùng gạt bật công tắc `Autonomous AI Trading` (hoặc nhấn `Run AI Step`).<br>5. `AITrader` tiếp tục giám sát vị thế khi tắt Auto; chỉ mở mới khi Auto bật hoặc có yêu cầu Run AI Step. Chu kỳ nền khoảng 15 giây kiểm tra tín hiệu `SuperTrend + AI` (và xác nhận LLM nếu được bật).<br>6. `RiskManager` kiểm tra các chốt chặn: giá trực tiếp và tuổi dữ liệu, tổng khối lượng, số lệnh, DD, News Shield và cooldown. Lệnh tay cũng đi qua kiểm tra rủi ro.<br>7. `ExecutionBackend` thực thi mở/đóng lệnh trên `Paper Broker` (bảng `paper_positions`) hoặc gửi lệnh tới một gateway đã chọn. Backend `MT5_IPC` chỉ phát tín hiệu để EA xử lý; không tạo ticket Paper giả.<br>8. Hệ thống ghi nhật ký quyết định (`decision_log`), cập nhật bảng vị thế trên Web và gửi thông báo về Telegram. |
| **Ngoại lệ** | 6.1 Vi phạm giới hạn rủi ro (vượt `Max Open Orders` hoặc chạm `Max DD Cutoff`)<br>    6.1.1 `RiskManager` từ chối lệnh mới (hoặc kích hoạt đóng khẩn cấp toàn bộ vị thế khi chạm DD Cutoff)<br>    6.1.2 Hệ thống ghi nhận sự kiện bảo vệ vốn và bắn cảnh báo khẩn cấp về Telegram<br>7.1 Cổng `MT5_GATEWAY` bị ngắt kết nối trong lúc gửi lệnh<br>    7.1.1 Hệ thống bắt ngoại lệ an toàn, hiển thị thông báo lỗi tại hộp `Decision Feed`<br>    7.1.2 Hệ thống ghi lỗi và chặn mở mới; không xem lỗi đọc vị thế là danh mục rỗng. Khi đóng khẩn cấp chỉ thành công một phần, hệ thống báo rõ số vị thế còn lại |

##### c. Biểu đồ tuần tự

![Hình 3.11a: Biểu đồ tuần tự giám sát vị thế và kiểm tra dữ liệu](hinh_anh/uml_verified/10a_seq_monitoring.png)

![Hình 3.11b: Biểu đồ tuần tự kiểm tra rủi ro và mở mới theo backend](hinh_anh/uml_verified/10b_seq_execution.png)

### 3.2.4 Biểu đồ lớp tổng thể hệ thống (Class Diagram)

Ba góc nhìn dưới đây thể hiện các lớp và thành viên chính có trong mã nguồn. Mũi tên tam giác rỗng chỉ quan hệ kế thừa; mũi tên nét đứt chỉ phụ thuộc. Tên lớp, phương thức, quan hệ kế thừa Python và khóa ngoại SQLite được kiểm tra bằng `bao_cao/generate_verified_uml.py`. Đây là các góc nhìn chọn lọc, không liệt kê toàn bộ thuộc tính hoặc nhánh xử lý.

![Hình 3.12a: Biểu đồ lớp xử lý dữ liệu và mô hình AI](hinh_anh/uml_verified/11a_class_ai.png)

![Hình 3.12b: Biểu đồ lớp điều phối giao dịch và các backend thực thi](hinh_anh/uml_verified/11b_class_execution.png)

![Hình 3.12c: Biểu đồ lớp các chiến lược backtest](hinh_anh/uml_verified/11c_class_strategies.png)

`MT5IPCExecutionBackend` kế thừa `MT5GatewayExecutionBackend`, còn Paper và Gateway kế thừa `BaseExecutionBackend`. Ba chiến lược có AI còn dùng `_AISignalMixin`; các chiến lược thuần chỉ báo không cần AI. `CGridManager` là lớp trong EA MQL5. `OrderManager.mqh`, `Dashboard.mqh` và `FileBridge.mqh` là module chứa hàm, không biểu diễn thành lớp giả; Python không gọi trực tiếp phương thức MQL5.
---

## 3.3 Cài đặt chi tiết các phân hệ phần mềm

### 3.3.1 Môi trường phát triển và Công nghệ sử dụng

Toàn bộ hệ thống VQuant 360 được tổ chức theo cấu trúc hướng module rõ ràng, tách biệt hoàn toàn giữa phân hệ máy chủ Backend/AI viết bằng Python, phân hệ Robot giao dịch hướng đối tượng trên MQL5, phân hệ dữ liệu lịch sử cùng bộ kiểm thử tự động.

**Bảng 3.6: Công nghệ, ngôn ngữ và thư viện sử dụng trong hệ thống VQuant**

| Thành phần | Công nghệ / Thư viện | Vai trò cụ thể trong hệ thống |
| :--- | :--- | :--- |
| **Ngôn ngữ Backend & AI** | Python 3.11 | Xây dựng toàn bộ lõi xử lý dữ liệu, huấn luyện AI, Backtest Engine và máy chủ Web API. |
| **Web Framework & UI** | FastAPI, Uvicorn, Jinja2, Lightweight Charts | Cung cấp 7 nhóm REST API bất đồng bộ và giao diện Web Portal 6 tab có biểu đồ nến tương tác. |
| **Cơ sở dữ liệu** | SQLite3 | Lưu trữ tập trung 10 bảng nghiệp vụ không cần cài đặt dịch vụ cơ sở dữ liệu ngoài. |
| **Học máy & Học sâu** | Scikit-learn, TensorFlow/Keras, NumPy, Pandas | Trích xuất 24 đặc trưng dừng, chuẩn hóa `RobustScaler`, huấn luyện `CNN-BiGRU-Attention` và `Sklearn_Temporal_Ensemble`. |
| **NLP & LLM** | Transformers (FinBERT), VADER, OpenAI-Compatible API | Chấm điểm cảm xúc tin tức tài chính và vận hành trợ lý phân tích `Live XAUUSD AI Analyst`. |
| **Giao dịch thực tế** | MetaTrader 5, Python `MetaTrader5` API, MQL5 OOP | Kết nối khớp lệnh trực tiếp từ Python sang MT5 và vận hành Robot giao dịch hướng đối tượng kèm bảng điều khiển trên biểu đồ. |
| **Cảnh báo từ xa** | `python-telegram-bot`, Telegram REST API | Gửi thông báo đẩy 24/7 và nhận lệnh điều khiển từ xa theo phân quyền quản trị viên. |

---

### 3.3.2 Phân hệ Tiền xử lý nhân quả, Gán nhãn Triple-Barrier và Huấn luyện chống rò rỉ

Để khắc phục hiện tượng dịch chuyển phân phối khi giá vàng biến động mạnh qua nhiều năm (từ vùng 2.300 USD lên trên 3.700 USD), phân hệ `FeatureEngine` hiện thực hóa đúng **24 đặc trưng dừng nhân quả thuộc 6 nhóm** đã định nghĩa tại Bảng 2.1 (Chương 2) với các chốt chặn kỹ thuật nghiêm ngặt trong mã nguồn:
- **Tính đặc trưng theo dữ liệu quá khứ:** Toàn bộ đường trung bình hàm mũ (`EMA`), độ biến động Wilder (`ATR 14`) và chỉ báo xung lượng chỉ tính trên các cây nến quá khứ, tuyệt đối không sử dụng phép điền ngược tương lai (`.bfill()`), đồng thời thay thế an toàn các giá trị vô cực hoặc thiếu hụt giai đoạn khởi động về giá trị trung tính `0.0`.
- **Đóng gói chuỗi đa chế độ:** Các bản ghi đặc trưng được trượt thành tensor 3 chiều kích thước `(N, 50, 24)` cho kiến trúc học sâu `CNN-BiGRU-Attention`, đồng thời trích xuất vector đặc trưng tóm tắt đa tỷ lệ (giá trị cuối, trung bình, độ lệch chuẩn, xung lượng ngắn/dài hạn) phục vụ mô hình tổ hợp cây quyết định tốc độ cao `Sklearn_Temporal_Ensemble` (`HistGradientBoosting` kết hợp `RandomForest`) khi vận hành trên môi trường thuần CPU.

Ở bước tạo nhãn huấn luyện, đồ án cài đặt phương pháp gán nhãn **Triple-Barrier** theo đề xuất của Marcos López de Prado [1] với chân trời $H = 4$ nến H4 và hai rào cản đối xứng theo độ biến động thực tế $ATR_{14}$:

$$
B_{\text{upper}, t} = C_t + 1.25 \times ATR_{14, t} \quad ; \quad B_{\text{lower}, t} = C_t - 1.25 \times ATR_{14, t}
$$

Trong đó:
- $C_t$ là giá đóng cửa tại cây nến thứ $t$; $ATR_{14, t}$ là độ biến động thực tế trung bình Wilder chu kỳ 14 tại thời điểm $t$.
- Nếu trong $H = 4$ nến kế tiếp, giá chạm $B_{\text{upper}, t}$ trước thì gán nhãn `BUY (1)`; chạm $B_{\text{lower}, t}$ trước thì gán nhãn `SELL (2)`; nếu không chạm dứt khoát rào cản nào thì gán nhãn `HOLD (0)`.

Quá trình huấn luyện trong phân hệ `ModelTrainer` tuân thủ nguyên tắc chống rò rỉ dữ liệu chuỗi thời gian: chia tập theo đúng thứ tự thời gian **Train (70%) – Purge Gap – Validation (15%) – Purge Gap – Test (15%)**, khoảng đệm bằng `TIME_STEPS + horizon = 54` nến, và chỉ khớp (`fit`) bộ chuẩn hóa `RobustScaler` duy nhất trên tập Train. Toàn bộ cơ chế gán nhãn Triple-Barrier (trái) và chia tập có khoảng đệm chống rò rỉ (phải) được minh họa trực quan trên Hình 3.13:

![Hình 3.13: Minh họa cơ chế gán nhãn Triple-Barrier theo ATR(14) và chia tập chống rò rỉ Purged Split](hinh_anh/hinh_3_x_triple_barrier_purge.png)

Toàn bộ tham số và siêu tham số (Hyperparameters) triển khai thực tế trong mã nguồn được tổng hợp tại Bảng 3.7:

**Bảng 3.7: Bảng tổng hợp tham số và siêu tham số xây dựng mô hình AI và hệ thống VQuant**

| Phân hệ / Thành phần | Tên tham số / Siêu tham số | Giá trị cấu hình | Ý nghĩa và cơ sở lựa chọn |
| :--- | :--- | :---: | :--- |
| **Tiền xử lý & Nhãn** | Độ dài chuỗi đầu vào (`TIME_STEPS`) | `50` nến H4 | Tương đương ~8,3 ngày giao dịch, đủ nắm bắt cấu trúc sóng ngắn và trung hạn. |
| | Số đặc trưng dừng (`n_features`) | `24` đặc trưng | Chuẩn hóa tương đối theo giá hoặc ATR, loại bỏ giá tuyệt đối để tránh dịch chuyển phân phối. |
| | Chân trời gán nhãn (`horizon`) | `4` nến H4 | Dự báo biến động trong 16 giờ tiếp theo, giảm nhiễu ngẫu nhiên từng nến lẻ. |
| | Rào cản Triple-Barrier (`tp/sl_atr_mult`) | `1,25 × ATR(14)` | Rào cản đối xứng co giãn theo độ biến động thực tế của vàng. |
| | Bộ chuẩn hóa (`Scaler`) | `RobustScaler` (`clip [-6, 6]`) | Chống ảnh hưởng từ các điểm ngoại lai (outlier) khi có bão tin vĩ mô. |
| | Tỷ lệ chia tập & Khoảng đệm (`Purge`) | `70% / 15% / 15%` (`54` nến) | Chia theo dòng thời gian, giảm nguy cơ rò rỉ giữa các tập theo thời gian. |
| **Kiến trúc Học máy / Học sâu** | Lớp tích chập 1D (`Conv1D`) | `48` & `32` filters (`kernel=3`) | Trích xuất hình thái cụm 3 nến liên tiếp kết hợp `BatchNormalization`. |
| | Mạng hồi quy 2 chiều (`BiGRU`) | `32` units × 2 chiều | Học quan hệ phụ thuộc hai chiều của chuỗi đặc trưng sau `MaxPooling1D(2)`. |
| | Cơ chế chú ý (`MultiHeadAttention`) | `4` heads, `key_dim = 16` | Tập trung trọng số vào các nến bước ngoặt, có Residual Connection & LayerNorm. |
| | Điều chuẩn & Tối ưu hóa | `Dropout(0.25)`, `Adam(lr=0.0008)` | Chống quá khớp (`EarlyStopping patience=10`, `ReduceLROnPlateau`, `batch_size=32`, `epochs=50`). |
| | Tổ hợp CPU (`Sklearn_Temporal_Ensemble`) | `HistGB(iter=200)` + `RF(220 trees)` | Tổ hợp mềm (`Soft Voting`) có cân bằng trọng số lớp trên đặc trưng chuỗi đa tỷ lệ. |
| **Ensemble & Thực thi** | Số mẫu láng giềng (`KNN top_k`) | `5` mẫu (`window = 50` nến) | Bù trừ xác suất dựa trên 5 quỹ đạo 50 nến quá khứ có Cosine cao nhất. |
| | Chỉ báo xu hướng (`SuperTrend`) | `period = 10`, `mult = 2,5 – 3,0` | Xác định pha tăng/giảm trực quan trên biểu đồ và khung thực thi M15/H1. |
| | Ngưỡng cổng quyết định (`Decision Gate`) | `P ≥ 45%`, chênh `≥ 12%` | Lọc bỏ tín hiệu nhiễu khi xác suất giữa BUY và SELL giằng co (`min_signal_margin = 0.12`). |
| | Quản trị rủi ro (`Risk / Watchdog`) | `DD Cutoff = 20%–35%`, `Watchdog = 4h` | Yêu cầu đóng khi chạm DD Cutoff; tín hiệu quá hạn chỉ chặn mở giỏ mới, không đóng giỏ hiện hữu. |

---

### 3.3.3 Phân hệ Lõi AI Ensemble, SuperTrend và Trợ lý LLM
Lõi suy luận (`AIEngine`) hợp nhất 4 bước: (1) chỉ nạp nến đã đóng cửa (`closed_only=True`) để chống nhảy tín hiệu giả; (2) kết hợp xác suất từ mô hình đã huấn luyện với độ lệch lịch sử `pattern_bias` (Top 5 mẫu hình 50 nến KNN) và điểm cảm xúc tin tức thực; (3) lọc qua cổng quyết định `Decision Gate` (`P ≥ 45%`, chênh `≥ 12%`), ép `NEUTRAL` khi gặp bão tin đỏ, ghi giải thích định lượng vào `signal_logs` và bắn cảnh báo Telegram; (4) hỗ trợ hỏi đáp thị trường tiếng Việt qua `LLM Analyst` (tự động chuyển dự phòng sang `Local Quant Engine` nếu chưa gắn API Key).

---

### 3.3.4 Phân hệ Thực thi trên MetaTrader 5 và Kiến trúc Robot MQL5 OOP

Trọng tâm thực thi tốc độ cao của hệ thống được triển khai trực tiếp trên **MetaTrader 5** thông qua Robot **V Capital OOP** viết bằng MQL5 hướng đối tượng (7 nhóm chức năng, có bộ đệm `PosCache`; chưa có phép đo phân vị độ trễ từng tick), minh họa trực quan trên Hình 3.14:

![Hình 3.14: Kiến trúc 7 phân hệ Robot MQL5 OOP và luồng xử lý từng tick trên MetaTrader 5](hinh_anh/review_mql5_pipeline.png)

Như thể hiện trên Hình 3.14, hệ thống hỗ trợ đồng thời 3 chế độ thực thi linh hoạt (`BaseExecutionBackend`):
- **Kênh Robot MQL5 (`MT5_IPC`):** Python chỉ gửi hướng giao dịch sau kiểm tra điều kiện cho phép. Ghi tệp thành công trả trạng thái SIGNAL_DISPATCHED, không tạo ticket hay lệnh Paper. Chọn một LOCAL_MT5 tương ứng để đọc vị thế thực; EA quyết định lot, lưới DCA và TP/SL theo Inputs riêng. Giao thức hiện chưa xác nhận khớp lệnh hoặc tương quan từng tín hiệu với từng ticket. Khi thu hồi tín hiệu, EA ngừng mở giỏ mới theo hướng cũ; giỏ đang có lệnh vẫn được quản lý bởi EA.
- **Kênh Điều phối trực tiếp (`MT5_GATEWAY`):** Chọn một gateway đang hoạt động để kiểm tra rủi ro cho đúng tài khoản; Python xác minh giá trực tiếp còn hạn, vị thế và số dư trước khi gửi lệnh. Việc quản lý danh sách nhiều gateway được giữ lại, nhưng phát lệnh đồng thời tới nhiều tài khoản bị chặn cho tới khi có kiểm soát rủi ro riêng từng tài khoản.
- **Kênh Tài khoản giả lập (`Paper Broker`):** Mô phỏng khớp lệnh lưu trên 3 bảng SQLite phục vụ kiểm thử không rủi ro.

---

### 3.3.5 Giao diện vận hành hệ thống (Trình tự từ Cấu hình → Thực thi → Giám sát)

Để người đọc dễ hình dung trọn vẹn luồng sử dụng thực tế, giao diện sản phẩm được trình bày theo đúng thứ tự vận hành của nhà giao dịch từ bước cài đặt trên **MetaTrader 5**, theo dõi lệnh trực tiếp, giám sát phân tích AI trên **Web Portal** đến nhận cảnh báo di động qua **Telegram**:

#### 1. Bước 1 — Cấu hình tham số Robot trực tiếp trong cửa sổ `Inputs` của MetaTrader 5

Trước khi kích hoạt Robot lên biểu đồ `XAUUSDm`, người dùng tùy biến trực tiếp các tham số tiếng Việt trong cửa sổ `Inputs` (Hình 3.15): phần trên cùng cấu hình ngôn ngữ (`LANG_VI`), chế độ 2 chiều (`CHE_DO_BUY_VA_SELL`), chốt lời rổ (`1000 points`), cắt lỗ `DD Cutoff` (`35%`); phần giữa khai báo 3 chuỗi ma trận 6 tầng (`Matrix_Volume_Caps`, `Matrix_Start_Lots`, `Matrix_Grid_Distances`); phần dưới thiết lập bộ lọc giãn lưới `ATR(14)` và bộ lọc xu hướng `EMA 21/89` (`H4/H1`).

![Hình 3.15: Giao diện cửa sổ Inputs cấu hình tham số ma trận lưới DCA, bộ lọc ATR và EMA của Robot trên MetaTrader 5](hinh_anh/giao_dien/02_mt5_inputs.jpg)

#### 2. Bước 2 — Vận hành trực tiếp và Bảng điều khiển Dashboard trên biểu đồ MetaTrader 5

Sau khi nạp cấu hình, bảng **Dashboard** hiển thị ngay bên trái biểu đồ nến `XAUUSDm` (Hình 3.16) gồm 4 vùng thông tin trực quan từ trên xuống dưới: (1) Thông số tài khoản (`Balance: 1.097,40 USD`, `Equity`, `Margin Level`, `Spread`); (2) Thống kê giỏ lệnh (`Orders: 3/999`, mục tiêu chốt lời chung `Sell TP: 3.631,324`, trạng thái lá chắn `ATR Shield: Safe 9764 pts`); (3) Trạng thái kết nối AI (`AI Bridge: ONLINE`, `AI Signal: SELL 72,4%`, `Cut Loss: ON 35%`); và (4) Ba nút bấm tương tác trực tiếp (`MODE`, `AI: ON (FILTER)`, `ĐÓNG TẤT CẢ LỆNH`) đồng bộ với danh sách 3 lệnh `SELL` đang chạy ở tab `Trade` phía dưới.

![Hình 3.16: Giao diện biểu đồ MetaTrader 5 gắn Robot V Capital OOP với bảng Dashboard hiển thị trạng thái AI ONLINE và giỏ lệnh thực tế](hinh_anh/giao_dien/01_mt5_live_dashboard.jpg)

#### 3. Bước 3 — Giám sát phân tích AI và Giải thích định lượng trên Web Portal (`XAU/USD Desk`)

Song song với MT5, màn hình `XAU/USD Desk` (Hình 3.17) cung cấp góc nhìn phân tích trực quan gồm: hàng thẻ KPI phía trên (giá trực tiếp `3.640,66 USD`, tín hiệu `SuperTrend BEARISH`, vốn thả nổi), biểu đồ nến tích hợp dải `SuperTrend` và `EMA 20/50` bên trái, cùng khung **AI Signal & Analyst** bên phải hiển thị thanh xác suất 3 lớp (`BUY 25,3% | HOLD 33,3% | SELL 41,4%`), lời giải thích định lượng và nhận định hỗ trợ/kháng cự của `Local Quant Engine`.

![Hình 3.17: Giao diện XAU/USD Desk hiển thị biểu đồ nến SuperTrend, thanh xác suất 3 lớp và nhận định định lượng AI](hinh_anh/giao_dien/05_web_xau_desk.jpg)

#### 4. Bước 4 — Điều phối giao dịch tự động đồng bộ thời gian thực (`AI Trade Desk`)

Màn hình `AI Trade Desk` (Hình 3.18) đồng bộ song song liên tục mỗi 2 giây toàn bộ số dư và vị thế từ MT5 (`Balance: 1.109,42 USD`, `Margin: 25,46 USD`, `Open Positions: 14 lệnh / 0,14 lot`). Cột trái hiển thị công tắc `Autonomous AI Trading` (đang chạy chu kỳ `#920`), nút đặt lệnh tay và luồng nhật ký quyết định; cột phải cho phép điều chỉnh nhanh chiến lược (`SuperTrend + AI`), `Base Lot`, `TP/SL`, `Max DD Cutoff`, `Auto-Flip`, `Grid DCA` và `News Shield`.

![Hình 3.18: Giao diện AI Trade Desk vận hành tự động và đồng bộ thời gian thực thông số tài khoản trực tiếp với MetaTrader 5](hinh_anh/giao_dien/06_web_trade_desk.jpg)

#### 5. Bước 5 — Cảnh báo sớm tin tức vĩ mô và khớp lệnh tự động qua `Telegram Bot`

Hình 3.19 ghi lại giao diện kênh `@Auto_Trading_23_Bot` hoạt động thực tế trong phiên tối 04/12/2026: nửa trên là chuỗi thông báo khớp lệnh tự động (`AI mở lệnh SELL — Conf 70%`) kèm số ticket MT5; nửa dưới là 3 cảnh báo sớm lúc `20:26` (*CÒN 3 PHÚT* trước giờ ra tin `20:30`) cho các sự kiện Đỏ kinh tế Mỹ (`Average Hourly Earnings`, `Non-Farm Employment Change`, `Unemployment Rate` kèm điểm `NLP Score: +0.296 → BULLISH GOLD`).

![Hình 3.19: Giao diện Telegram Bot nhận thông báo khớp lệnh AI và cảnh báo sớm tin tức vĩ mô Non-Farm chấm điểm NLP](hinh_anh/giao_dien/08_telegram_alerts.jpg)

---

## 3.4 Thực nghiệm, Kiểm thử và Đánh giá kết quả

### 3.4.1 Môi trường và Dữ liệu thực nghiệm

Quá trình huấn luyện, kiểm định định lượng và chạy thử nghiệm hệ thống được thực hiện trên môi trường thực tế với các thông số sau:
- **Phần cứng và hệ điều hành:** Máy tính cá nhân Windows 11, môi trường Python 3.11 độc lập và nền tảng MetaTrader 5.
- **Tài sản và dữ liệu lịch sử:** Đợt tái kiểm định ngày 05/12/2026 dùng hai CSV lưu trong dự án: 3.879 nến H4 và 4.326 nến M15. Khoảng thời gian, số mẫu sau xử lý và mã SHA-256 của từng tệp được lưu cùng kết quả. Nguồn gốc đầy đủ của từng bản ghi chưa được kiểm chứng độc lập; không xem mã băm là bằng chứng dữ liệu do broker xác thực. Các kết quả cũ 4.890 mẫu được trình bày riêng như hồ sơ phiên bản trước.
- **Tài khoản vận hành thử nghiệm (Forward Test):** Tài khoản Demo Hedge sàn Exness (vốn khởi điểm 2.000 – 5.000 USD) kết hợp tài khoản giả lập Paper Broker (10.000 USD trên SQLite).

---

### 3.4.2 Kết quả huấn luyện và đánh giá mô hình AI

#### 1. Kết quả so sánh được lưu từ phiên bản trước

Bảng 3.8 và Hình 3.20–3.22 giữ lại kết quả, biểu đồ đã lưu từ phiên bản trước để đối chiếu lịch sử. CSV kết quả cũ chưa kèm đầy đủ dấu thời gian chia tập và mã băm bộ trọng số. Vì vậy, các số liệu này chưa được tái lập bằng script benchmark hiện tại và không dùng để chứng minh hiệu quả của phiên bản đã chỉnh sửa.

**Bảng 3.8: Kết quả so sánh hiệu năng giữa các mô hình trên bài toán dự báo 3 lớp XAU/USD H4**

| Mô hình đánh giá | Accuracy (%) | Precision (%) | Recall (%) | F1-Score (%) | Thời gian train (s) | Độ trễ suy luận (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Random Forest (Baseline 1)** | 39,92 | 39,33 | 39,25 | 39,26 | 14,24 | 0,08 |
| **Standard LSTM (Baseline 2)** | 35,91 | 36,25 | 36,52 | 35,70 | 50,89 | 0,87 |
| **Standard GRU (Baseline 3)** | 35,64 | 36,24 | 35,97 | 35,64 | 59,82 | 0,94 |
| **Proposed Compact CNN-BiGRU** | 35,50 | 35,61 | 35,37 | 35,17 | 84,86 | 1,79 |

Hình 3.20 trực quan hóa các giá trị của Bảng 3.8. Đường 33,3% là mốc chọn ngẫu nhiên đều ba lớp; khoảng cách với đường này chưa đủ để kết luận khác biệt có ý nghĩa thống kê.

![Hình 3.20: Biểu đồ so sánh hiệu năng giữa các mô hình học máy và học sâu trên tập Test](hinh_anh/model_comparison_bar.png)

Hình 3.21 theo dõi quá trình hội tụ qua 16 epoch huấn luyện mạng `CNN-BiGRU-Attention`: bên trái là đường `Train Loss` (xanh) và `Val Loss` (đỏ nét đứt) hội tụ ổn định quanh mức `1,10` nhờ cơ chế `EarlyStopping`, bên phải là đường độ chính xác tăng dần lên vùng `36% – 38%` mà không bị quá khớp nghiêm trọng:

![Hình 3.21: Quá trình hội tụ hàm mất mát (Loss) và độ chính xác (Accuracy) khi huấn luyện mô hình](hinh_anh/training_history.png)

Ma trận nhầm lẫn chuẩn hóa trên Hình 3.22 cho thấy phân bố dự đoán giữa 3 lớp (`HOLD`, `BUY`, `SELL`), trong đó đường chéo chính đạt cao nhất ở lớp `BUY` (`40,1%`), phản ánh năng lực bắt nhịp xu hướng của mạng sâu nhưng vẫn tồn tại vùng giao thoa với lớp `HOLD` khi thị trường đi ngang:

![Hình 3.22: Ma trận nhầm lẫn (Confusion Matrix) của mô hình đề xuất CNN-BiGRU](hinh_anh/confusion_matrix_cnn_bigru.png)

#### 2. Hồ sơ huấn luyện ngày 04/12/2026 của phiên bản trước

Metadata và nhật ký ngày 04/12/2026 ghi nhận Sklearn_Temporal_Ensemble với Train/Val/Test = 3.412/685/685. Bảng 3.9 giữ nguyên các chỉ số của đợt này. Đây là tổ hợp cây HistGradientBoosting + Random Forest, không phải kết quả CNN-BiGRU-Attention. Bộ dữ liệu đầy đủ dùng ở đợt đó không được lưu thành snapshot độc lập, nên không so sánh trực tiếp mức tăng/giảm với đợt tái kiểm định hiện tại.

**Bảng 3.9: Kết quả đánh giá Out-of-Sample trên 685 nến H4 chưa từng thấy**

| Lớp dự báo | Precision (%) | Recall (%) | F1-Score (%) | Số mẫu kiểm thử (Support) |
| :--- | :---: | :---: | :---: | :---: |
| **HOLD (0)** | 41,00 | 64,00 | 50,00 | 250 |
| **BUY (1)** | 30,00 | 31,00 | 30,00 | 196 |
| **SELL (2)** | 41,00 | 16,00 | 23,00 | 239 |
| **Tổng thể (Accuracy / Macro Avg)** | **37,37** | **37,11** | **34,66** | **685 (Accuracy: 37,96%)** |

**Nhận xét khoa học:** Accuracy cũ 37,96% nhỉnh hơn mốc luôn chọn HOLD trên chính tập Test đó (250/685 = 36,50%), nhưng chưa có kiểm định phụ thuộc thời gian để xác nhận ý nghĩa thống kê. Kết quả tái lập trên CSV hiện có được trình bày riêng tại Mục 3.4.6; hiệu quả mô hình phân loại cần tách khỏi hiệu quả của chiến lược giao dịch.

---

### 3.4.3 Kết quả Backtesting định lượng trên MetaTrader 5 và Đối chứng chiến lược

Hình 3.23–3.25 và Bảng 3.10 là hồ sơ thử nghiệm MT5/Web được lưu trước đợt chỉnh sửa. Ảnh MT5 báo History Quality 100%, không đồng nghĩa mô phỏng chuẩn xác tuyệt đối. Hình 3.23 cho thấy Balance vượt 13.400 USD trong khi Equity cuối kỳ thấp hơn đáng kể; cần báo cáo gốc và trạng thái vị thế cuối kỳ để đối chiếu đầy đủ với Net Profit 1.165,69 USD ở Hình 3.24. Chưa có đủ hồ sơ để khẳng định hai ảnh có cùng cấu hình hoặc cùng thời điểm chốt số liệu.

![Hình 3.23: Giao diện MT5 Strategy Tester hiển thị cụm lệnh lưới DCA trên biểu đồ H1 và đường cong tăng trưởng vốn Balance/Equity](hinh_anh/giao_dien/03_mt5_tester_graph.jpg)

Toàn bộ chỉ số kiểm định và phân bố lãi/lỗ theo phiên của đợt chạy trên được trích xuất trực tiếp tại Hình 3.24 và tổng hợp đối chiếu trong Bảng 3.10 ngay bên dưới:

![Hình 3.24: Báo cáo thống kê chi tiết MT5 Strategy Tester và biểu đồ phân bố lợi nhuận theo giờ, ngày trong tuần](hinh_anh/giao_dien/04_mt5_tester_report.jpg)

**Bảng 3.10: Kết quả kiểm thử định lượng Robot V Capital OOP trên MT5 Strategy Tester (XAUUSDm, Vốn 10.000 USD)**

| Chỉ số đánh giá tài chính (MT5 Report) | Giá trị đạt được | Ngưỡng kỳ vọng chuẩn | Đánh giá |
| :--- | :---: | :---: | :--- |
| **Chất lượng dữ liệu lịch sử (`History Quality`)** | **100%** (504 bars / 120.768 ticks) | ≥ 90% | Chỉ số chất lượng do MT5 báo cáo |
| **Vốn khởi điểm → Tổng lợi nhuận ròng (`Net Profit`)** | **10.000,00 USD → +1.165,69 USD (+11,66% trong kỳ tháng 10/2026)** | Tăng trưởng dương | Tốt |
| **Tổng lãi gộp / Tổng lỗ gộp (`Gross Profit / Loss`)** | **+6.859,07 USD / -5.693,38 USD** | Lãi gộp > Lỗ gộp | Đạt |
| **Tổng số lệnh (`Total Trades` / `Deals`)** | **1.702 lệnh** (3.404 khớp lệnh) | Đủ lớn về mặt thống kê | Rất tốt |
| **Tỷ lệ thắng tổng thể (`Profit Trades %`)** | **75,79%** (1.290 thắng / 412 thua) | > 65% | Rất cao |
| **Tỷ lệ thắng theo chiều (`Short Won` / `Long Won`)** | **78,42%** (1.052 lệnh) / **71,54%** (650 lệnh) | Cân bằng 2 chiều > 70% | Ổn định cả Mua & Bán |
| **Hệ số lợi nhuận (`Profit Factor`) & Kỳ vọng (`Payoff`)** | **1,20** & **+0,68 USD / lệnh** | > 1,15 | Có lãi trong kỳ được ghi lại |
| **Tỷ số Sharpe (`Sharpe Ratio`)** | **1,86** | > 1,50 | Rất tốt |
| **Tương quan tuyến tính đường vốn (`LR Correlation`)** | **0,99** | Tiến gần 1,00 | Tăng trưởng cực đều |
| **Sụt giảm tối đa (`Equity / Balance Drawdown Max`)** | **15,99%** (2.098,26 USD) / **17,20%** (2.319,40 USD) | < 35% (`DD Cutoff`) | Drawdown quan sát trong kỳ |

**Nhận xét từ Hình 3.24 và Bảng 3.10:**
- **Phạm vi kết luận:** Các chỉ số Sharpe 1,86 và Equity Drawdown 15,99% chỉ mô tả kỳ thử nghiệm được lưu. Chưa dùng chúng để khẳng định sinh lời ổn định, an toàn vốn hoặc hiệu quả của phiên bản sau sửa lỗi.
- **Phân tích theo phiên giao dịch:** Nửa dưới Hình 3.24 cho thấy lợi nhuận duy trì xanh dương ổn định từ **Thứ Hai đến Thứ Năm**; rủi ro lỗ chủ yếu tập trung vào **khung 23:00 tối Thứ Sáu** — đây là cơ sở thực nghiệm trực tiếp để kích hoạt tham số giới hạn giờ giao dịch (`Limit_Trading_Hours`) và lá chắn `News Shield`.

Ảnh Backtest Lab ở Hình 3.25 ghi lại kết quả trước chỉnh sửa: SuperTrend + AI Filter đạt +79,47 USD trên 1.500 nến. Ảnh được giữ để minh họa giao diện và hồ sơ cũ; chưa xác nhận khoảng dữ liệu đó độc lập với tập huấn luyện. Đợt chạy lại trên CSV được trình bày tại Mục 3.4.7.

![Hình 3.25: Giao diện Backtest Lab kiểm thử chiến lược SuperTrend kết hợp bộ lọc AI trên dữ liệu nến thực tế từ MetaTrader 5](hinh_anh/giao_dien/07_web_backtest_lab.jpg)

---

### 3.4.4 Hồ sơ Forward Test trước chỉnh sửa

Các ảnh lưu trước chỉnh sửa minh họa vận hành trên tài khoản Demo Hedge sàn Exness (`414620480` – `Exness-MT5Trial6`):
- **Đồng bộ thời gian thực (Hình 3.16 & Hình 3.18):** Độ trễ kết nối thấp (~39 – 55 ms), khớp từng xu số dư và vị thế giữa MT5 và Web (`Balance: 1.109,42 USD`, `Margin: 25,46 USD`, `14 lệnh SELL / 0,14 lot`).
- **Dẫn hướng AI & Lá chắn ATR (Hình 3.16):** Tín hiệu `AI Signal: SELL (72,4%)` truyền ổn định qua `AI Bridge: ONLINE` kèm trạng thái `ATR Shield: Safe (9764 pts)` và đường chốt lời rổ `Sell TP: 3.631,324`.
- **Cảnh báo sớm tin tức vĩ mô (Hình 3.19):** Tự động quét lịch USD và gửi chính xác 3 cảnh báo sớm lúc `20:26` (*CÒN 3 PHÚT*) trước bản tin Non-Farm `20:30` tối 04/12/2026 kèm điểm cảm xúc NLP (`Unemployment Rate: +0.296 → BULLISH GOLD`).

---

### 3.4.5 Kiểm thử hồi quy sau chỉnh sửa ngày 05/12/2026

Bộ kiểm thử `tests/test_safety_regressions.py` gồm 44 ca, đã chạy đạt trên môi trường Python 3.11 bằng pytest. Các kiểm thử dùng SQLite riêng, giá và gateway giả lập; chặn kết nối HTTP và truy cập terminal MT5. Toàn bộ bộ kiểm thử hiện có đạt 54 ca, bỏ qua 1 ca tích hợp cần MT5/kết nối thật; kết quả JUnit được lưu tại `.test_runtime/all-results.xml`. Đây là kiểm thử chức năng và hồi quy, không thay thế Forward Test trên terminal sau thay đổi.

**Bảng 3.11: Nhóm kiểm thử hồi quy chức năng và an toàn thực thi**

| Nhóm | Tình huống và kết quả mong đợi | Kết quả |
| :--- | :--- | :---: |
| Phân quyền | VIEWER bị trả 403 trên các API thay đổi trạng thái; khách chưa đăng nhập bị trả 401; ADMIN được thao tác | Đạt |
| Cách ly phân tích | Khởi động Web và suy luận Paper không phát tín hiệu IPC | Đạt |
| Giám sát vị thế | Tạm dừng mở lệnh vẫn xử lý TP/SL Paper và kiểm tra rủi ro | Đạt |
| Lệnh tay | Chặn vượt tổng lot, số vị thế, News Shield và drawdown; lựa chọn PAPER không gọi backend thật | Đạt |
| Dữ liệu và gateway | Chặn giá và nến quá hạn/dự phòng khi giao dịch MT5; lỗi đọc vị thế không được coi là danh mục rỗng | Đạt |
| IPC | Không tạo lệnh Paper giả; ghi bản sao cục bộ không đồng nghĩa giao tới MT5 | Đạt |
| Mô hình và thời gian | Kiểm tra hash model/scaler, thứ tự đặc trưng, purge, mốc OOS và ánh xạ H1 | Đạt |

Các thay đổi về hành vi: phân tích không tự gửi lệnh; chỉ API quản trị và bộ điều phối được phép thay đổi trạng thái. Lệnh tay vẫn được phép khi tắt Auto nhưng phải qua các giới hạn rủi ro. Khi chạm DD Cutoff, hệ thống tạm dừng mở mới và tiếp tục kiểm tra vị thế còn lại. Chưa có xác nhận khớp lệnh cho kênh IPC; cần đối chiếu trên MT5. Việc chuyển gateway hoặc chế độ thực thi khi Auto đang chạy hoặc còn vị thế bị từ chối.

### 3.4.6 Tái lập mô hình trên CSV hiện có

Script `scripts/revalidate_offline.py` huấn luyện tổ hợp CPU với random_state=42, 24 đặc trưng và cửa sổ 50 nến. Tập H4 gồm 3879 bản ghi trước tiền xử lý. Số mẫu Train/Val/Test sau tạo chuỗi và purge lần lượt là 2628/516/517. Mốc kết thúc Train là 2026-02-22 20:00:00, kết thúc vùng Validation là 2026-07-07 12:00:00; tín hiệu Test đầu tiên có thể sử dụng từ 2026-07-20 12:00:00 sau khi nến H4 đóng.

**Bảng 3.12: Kết quả mô hình tái huấn luyện ngày 05/12/2026**

| Chỉ tiêu | Giá trị |
| :--- | :---: |
| Backend | Sklearn_Temporal_Ensemble |
| Accuracy Test | 35.40% |
| Macro Precision / Recall | 35.31% / 36.23% |
| Macro F1 | 33.81% |
| Baseline chọn lớp phổ biến từ Train (nhãn 0) | 33.85% Accuracy Test |
| Tham chiếu chọn lớp phổ biến nhất ngay trong Test | 36.36% |

![Hình 3.26: Ma trận nhầm lẫn theo số mẫu của tổ hợp CPU tái huấn luyện](hinh_anh/review_confusion_matrix.png)

Kết quả chưa chứng minh lợi thế dự báo ổn định. Mốc chọn lớp phổ biến ngay trong Test chỉ mô tả phân bố nhãn, không phải baseline được huấn luyện. Bộ model/scaler được lưu cùng mã băm SHA-256, danh sách đặc trưng theo thứ tự, phiên bản công thức và mốc thời gian chia tập; bộ nạp từ chối tổ hợp không khớp. Tệp `validation_summary.json` và `oos_predictions.csv` lưu số liệu để kiểm tra lại. Các chỉ số này chỉ thuộc tổ hợp cây; không thay thế đánh giá độc lập của mạng sâu.

### 3.4.7 Chạy lại Backtest Lab trên giai đoạn ngoài mẫu

Đợt tái kiểm định dùng 4326 nến M15 trong CSV, từ 31/07/2026 đến 09/10/2026, sau mốc OOS lưu trong metadata. Cấu hình chung: vốn 10.000 USD, lot cố định 0,05, đòn bẩy 1:500, spread 18 points theo quy ước point=0,01 USD, trượt giá 3 points, commission 7 USD/lot và mô phỏng swap. Mỗi chiến lược sử dụng cùng dữ liệu và cấu hình chi phí; 100 nến đầu dành cho khởi động chỉ báo.

**Bảng 3.13: Kết quả chạy lại ngoài mẫu trên CSV M15**

| Chiến lược | Số giao dịch | Lãi/lỗ ròng (USD) | Lợi nhuận (%) | Max DD (%) | Sharpe |
| :--- | :---: | :---: | :---: | :---: | :---: |
| SuperTrend | 119 | -522.45 | -5.22 | 25.98 | -0.40 |
| SuperTrend + AI Filter | 105 | -412.55 | -4.13 | 29.35 | -0.31 |
| EMA 21/89 | 281 | 1319.27 | 13.19 | 45.12 | 1.14 |

SuperTrend + AI giảm số giao dịch và giảm mức lỗ so với SuperTrend thuần trong kỳ này, nhưng vẫn lỗ và Max DD cao hơn. EMA có lợi nhuận dương kèm drawdown lớn. Vì vậy chưa có căn cứ kết luận chiến lược AI vượt trội hoặc đủ an toàn để vận hành vốn thật. DD Cutoff tính theo lỗ thả nổi/Balance khác Max DD từ đỉnh Equity, nên hai tỷ lệ có thể khác nhau. Bộ backtest là mô phỏng OHLC với giả định khớp lệnh, chưa tái hiện đầy đủ thanh khoản và độ trễ broker.

---

## 3.5 Kết luận chương 3

Trong Chương 3, đồ án đã trình bày quá trình quá trình phân tích, thiết kế, cài đặt và đánh giá thực nghiệm hệ thống hỗ trợ ra quyết định giao dịch tài chính VQuant 360:
–  Phân tích đầy đủ 6 tác nhân, 7 nhóm yêu cầu chức năng, yêu cầu phi chức năng và thiết lập kiến trúc tổng thể đa tầng lấy MetaTrader 5 và lõi AI làm trung tâm.
–  Thiết kế cơ sở dữ liệu quan hệ SQLite gồm 10 bảng nghiệp vụ và đặc tả chi tiết 4 module cốt lõi theo chuẩn hướng đối tượng (Use Case, Bảng kịch bản, Biểu đồ tuần tự, Sơ đồ lớp).
–  Cài đặt hoàn chỉnh bộ 24 đặc trưng dừng nhân quả, cơ chế gán nhãn Triple-Barrier, bảng siêu tham số huấn luyện chống rò rỉ dữ liệu, lõi AI Ensemble kết hợp SuperTrend và trợ lý LLM, Robot MQL5 OOP 7 phân hệ kèm Dashboard trên MT5, cổng giám sát Web Portal đồng bộ thời gian thực và kênh cảnh báo Telegram Bot.
–  Đợt tái lập trên CSV hiện có đạt Accuracy 35.40% và Macro F1 33.81%; bộ kiểm thử hồi quy đạt 54 ca và bỏ qua 1 ca tích hợp cần kết nối thật. Backtest ngoài mẫu cho thấy chiến lược SuperTrend + AI vẫn lỗ trong kỳ; các ảnh MT5 cũ được giữ làm hồ sơ lịch sử và cần Forward Test lại sau sửa lỗi.

---

# KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN

## 1. Kết luận chung của đồ án

Qua quá trình nghiên cứu lý thuyết, phân tích thiết kế và triển khai thực nghiệm qua 3 chương, đồ án tốt nghiệp *"Xây dựng hệ thống hỗ trợ ra quyết định giao dịch tài chính sử dụng dữ liệu chuỗi thời gian"* đã hiện thực hóa các phân hệ chính và đánh giá những giới hạn còn tồn tại:

1. **Về mặt lý thuyết:** Hệ thống hóa đầy đủ cơ sở toán học của 24 đặc trưng chuỗi thời gian dừng nhân quả, phương pháp gán nhãn Triple-Barrier, chỉ báo xu hướng SuperTrend, kiến trúc mạng học sâu `CNN-BiGRU-Attention`, thuật toán so khớp quỹ đạo nến Cosine Similarity, phân tích cảm xúc tin tức tài chính bằng NLP/LLM và nguyên lý quản lý vốn ma trận lưới DCA 6 tầng co giãn theo 4 chế độ biến động ATR.
2. **Về mặt kỹ thuật phần mềm:** Xây dựng hoàn chỉnh hệ sinh thái phần mềm **VQuant 360** kết hợp chặt chẽ giữa lõi AI Python và nền tảng **MetaTrader 5**: Robot giao dịch MQL5 chuẩn hướng đối tượng gồm 7 phân hệ có bảng điều khiển tương tác ngay trên biểu đồ; hệ thống kết nối và đồng bộ tài khoản đa cổng MT5 chu kỳ 2 giây; cơ sở dữ liệu SQLite 10 bảng phân quyền; cổng giám sát trực quan Web Portal tích hợp `Paper Broker`, `Backtest Lab` và trợ lý `LLM Analyst`; cùng kênh cảnh báo tin tức vĩ mô và giao dịch tự động qua Telegram Bot.
3. **Về mặt thực nghiệm:** Tái lập tổ hợp CPU với khoảng đệm thời gian và bộ trọng số có kiểm tra toàn vẹn (Accuracy 35.40%, Macro F1 33.81%). Kiểm thử hồi quy phần mềm đạt 54 ca, bỏ qua 1 ca tích hợp cần kết nối thật; kết quả backtest ngoài mẫu chưa chứng minh lợi thế sinh lời của chiến lược AI. Các số liệu MT5 trước sửa lỗi được phân biệt rõ với kết quả hiện tại.

## 2. Các mặt hạn chế còn tồn tại

1. **Hiệu quả dự báo còn hạn chế:** Kết quả tái lập chưa chứng minh lợi thế ổn định so với các baseline đơn giản. Chưa có kiểm định độ bất định có xét phụ thuộc chuỗi thời gian; cần nhiều giai đoạn thị trường và đánh giá riêng đóng góp của từng thành phần.
2. **Rủi ro đuôi khi thị trường biến động cực đoan:** Với chiến lược lưới DCA, trong các sự kiện thiên nga đen (giá chạy một chiều hàng trăm USD không hồi), mức sụt giảm tài khoản vẫn có thể chạm ngưỡng cắt lỗ `Max DD Cutoff` (30–35%).
3. **Phụ thuộc hạ tầng bên ngoài:** Tính năng trợ lý phân tích `Live XAUUSD AI Analyst` phụ thuộc vào kết nối và hạn mức API Key của nhà cung cấp LLM bên ngoài; luồng tin tức vĩ mô phụ thuộc độ ổn định của nguồn cấp lịch kinh tế.

## 3. Hướng nghiên cứu và phát triển trong tương lai

1. **Nâng cấp thuật toán AI bằng Học tăng cường (Deep Reinforcement Learning):** Áp dụng các thuật toán như PPO hoặc SAC để tác tử AI tự học trực tiếp chính sách phân bổ khối lượng lệnh và điểm cắt lỗ/chốt lời động tối ưu theo tỷ số Sharpe thay vì chỉ phân loại hướng đi rời rạc.
2. **Mở rộng đa danh mục tài sản (Multi-Asset Portfolio):** Mở rộng hệ thống sang các cặp ngoại hối chính (`EUR/USD`, `GBP/USD`), chỉ số chứng khoán (`US30`, `NAS100`) và tiền mã hóa (`BTC/USD`) kết hợp quản trị tương quan chéo để phân tán rủi ro.
3. **Triển khai hạ tầng đám mây (Cloud & Containerization):** Đóng gói toàn bộ hệ thống bằng Docker, nâng cấp cơ sở dữ liệu lên PostgreSQL/TimescaleDB để lưu trữ hàng triệu bản ghi tick giá và phục vụ nhiều nhà giao dịch truy cập đồng thời trên môi trường sản xuất.
