# CHƯƠNG 2. CƠ SỞ LÝ THUYẾT VÀ CÔNG NGHỆ ÁP DỤNG

*Chương 2 trình bày cơ sở lý thuyết toán học và các công nghệ nền tảng được áp dụng trong hệ thống hỗ trợ ra quyết định VQuant. Nội dung bao gồm: đặc điểm dữ liệu chuỗi thời gian XAU/USD, 24 đặc trưng dừng nhân quả và chỉ báo xu hướng SuperTrend; cơ sở toán học của mạng tích chập 1D-CNN, mạng hồi quy BiGRU, cơ chế Multi-Head Attention và mô hình đề xuất CNN-BiGRU-Attention; thuật toán so khớp mẫu hình Cosine Similarity; mô hình xử lý ngôn ngữ tự nhiên FinBERT, VADER và trợ lý LLM; nền tảng Web FastAPI/SQLite, MetaTrader 5 (MQL5) và giao tiếp liên tiến trình IPC; thuật toán quản lý vốn ma trận DCA co giãn theo ATR; cùng các độ đo đánh giá hệ thống.*

---

## 2.1 Phân tích kỹ thuật và xử lý dữ liệu chuỗi thời gian

### 2.1.1 Đặc điểm dữ liệu cặp tỷ giá XAU/USD
Dữ liệu XAU/USD có biến động thay đổi theo thời gian, chịu ảnh hưởng của thanh khoản phiên giao dịch và các sự kiện kinh tế. Đồ án sử dụng chuỗi nến lịch sử để đánh giá thực nghiệm; chưa ước lượng thống kê tỷ lệ thời gian đi ngang hay xác nhận một mức biên độ ngày cố định.

### 2.1.2 Hệ 24 đặc trưng dừng nhân quả và Chỉ báo xu hướng SuperTrend
Để chuyển đổi dữ liệu nến thô (OHLCV) thành không gian đặc trưng toán học phục vụ huấn luyện mô hình học máy/học sâu mà không bị dịch chuyển phân phối khi giá vàng biến động mạnh qua nhiều năm, hệ thống loại bỏ hoàn toàn các cột giá tuyệt đối và trích xuất **24 đặc trưng dừng nhân quả (Stationary & Causal Features)** thuộc 6 nhóm chính (chuẩn hóa bằng `RobustScaler` chỉ huấn luyện trên tập Train). Bảng 2.1 tổng hợp chi tiết 24 đặc trưng được cài đặt trong phân hệ Trích xuất đặc trưng:

**Bảng 2.1: Bảng tổng hợp 24 đặc trưng dừng nhân quả đầu vào của hệ thống**

| STT | Tên đặc trưng | Nhóm chỉ báo | Ký hiệu / Công thức định lượng | Chuẩn hóa |
| :---: | :--- | :--- | :--- | :---: |
| 1 | **log_ret_1** | Tỷ suất sinh lợi | $100 \times \ln(Close_t / Close_{t-1})$ (chân trời 1 nến) | RobustScaler |
| 2 | **log_ret_3** | Tỷ suất sinh lợi | $100 \times \ln(Close_t / Close_{t-3})$ (chân trời 3 nến) | RobustScaler |
| 3 | **log_ret_6** | Tỷ suất sinh lợi | $100 \times \ln(Close_t / Close_{t-6})$ (chân trời 6 nến) | RobustScaler |
| 4 | **log_ret_12** | Tỷ suất sinh lợi | $100 \times \ln(Close_t / Close_{t-12})$ (chân trời 12 nến) | RobustScaler |
| 5 | **body_atr** | Cấu trúc nến | $(Close - Open) / ATR_{14}$ | RobustScaler |
| 6 | **upper_wick_atr** | Cấu trúc nến | $(High - \max(Open, Close)) / ATR_{14}$ | RobustScaler |
| 7 | **lower_wick_atr** | Cấu trúc nến | $(\min(Open, Close) - Low) / ATR_{14}$ | RobustScaler |
| 8 | **hl_range_pct** | Cấu trúc nến | $((High - Low) / Close) \times 100$ | RobustScaler |
| 9 | **rsi_norm** | Xung lượng | $(RSI_{14} - 50) / 50$ | $[-1, 1]$ |
| 10 | **stoch_k_norm** | Xung lượng | $(\%K_{14} - 50) / 50$ | $[-1, 1]$ |
| 11 | **stoch_d_norm** | Xung lượng | $(\%D_3 - 50) / 50$ | $[-1, 1]$ |
| 12 | **roc_10** | Xung lượng | Tốc độ thay đổi giá 10 chu kỳ (%) | RobustScaler |
| 13 | **ema_spread_pct** | Xu hướng dừng | $((EMA_{20} - EMA_{50}) / Close) \times 100$ | RobustScaler |
| 14 | **close_ema20_atr** | Xu hướng dừng | $(Close - EMA_{20}) / ATR_{14}$ | RobustScaler |
| 15 | **close_ema50_atr** | Xu hướng dừng | $(Close - EMA_{50}) / ATR_{14}$ | RobustScaler |
| 16 | **macd_norm** | Xu hướng dừng | $100 \times (EMA_{12} - EMA_{26}) / Close$ | RobustScaler |
| 17 | **macd_signal_norm** | Xu hướng dừng | $100 \times EMA_9(\text{MACD}) / Close$ | RobustScaler |
| 18 | **macd_diff_norm** | Xu hướng dừng | $100 \times (\text{MACD} - \text{Signal}) / Close$ | RobustScaler |
| 19 | **bb_width** | Biến động | $100 \times (\text{Upper} - \text{Lower}) / \text{Middle}$ | RobustScaler |
| 20 | **bb_pct** | Biến động | $(Close - \text{Lower}) / (\text{Upper} - \text{Lower})$ | $[0, 1]$ |
| 21 | **atr_norm** | Biến động | $(ATR_{14} / Close) \times 100$ | RobustScaler |
| 22 | **vol_ratio** | Khối lượng | `log1p(clip(Volume/SMA20(Volume), 0, 20))` | RobustScaler |
| 23 | **hour_sin** | Chu kỳ phiên | $\sin(2\pi \times \text{hour} / 24)$ | $[-1, 1]$ |
| 24 | **hour_cos** | Chu kỳ phiên | $\cos(2\pi \times \text{hour} / 24)$ | $[-1, 1]$ |

Các biến đổi tương đối nhằm giảm ảnh hưởng thang giá; đồ án chưa thực hiện kiểm định tính dừng riêng cho mọi đặc trưng. Mọi cột đầu vào trong Bảng 2.1 đều được biến đổi tiếp bằng RobustScaler chỉ khớp trên Train, sau đó chặn về [-6, 6]. Các khoảng [-1, 1] hoặc [0, 1] trong bảng mô tả giá trị trước bước scaler; công thức có bổ sung epsilon nhỏ để tránh chia cho 0.

Bên cạnh bộ 24 đặc trưng trên, hệ thống còn sử dụng **Chỉ báo xu hướng SuperTrend** trên biểu đồ và tầng giao dịch (`FeatureEngine.compute_supertrend`) nhằm xác định nhanh pha tăng (BULLISH) hoặc pha giảm (BEARISH) dựa trên đường trung bình giá nến và bội số biến động $m \times ATR_p$:

$$B_{\text{up}, t} = \frac{High_t + Low_t}{2} + m \times ATR_{p, t} \quad ; \quad B_{\text{down}, t} = \frac{High_t + Low_t}{2} - m \times ATR_{p, t}$$

Trong đó:
–  $High_t, Low_t$: Giá cao nhất và thấp nhất của cây nến thứ $t$;
–  $ATR_{p, t}$: Chỉ báo biến động thực tế trung bình theo chu kỳ $p$ (mặc định $p = 10$);
–  $m$: Hệ số nhân biên độ (mặc định $m = 2.5$ hoặc $3.0$); khi giá đóng cửa vượt lên trên dải $B_{\text{up}}$ thì SuperTrend chuyển sang xu hướng tăng (BULLISH), và khi cắt xuống dưới dải $B_{\text{down}}$ thì chuyển sang xu hướng giảm (BEARISH).

Trong các chỉ báo trên, **Độ biến động thực tế trung bình (Average True Range - ATR)** và **Chỉ số sức mạnh tương đối (RSI)** do J. Welles Wilder đề xuất [6] đóng vai trò trọng tâm trong toàn bộ hệ sinh thái VQuant. ATR vừa là đặc trưng đầu vào cho mô hình AI, vừa là tham số điều khiển thuật toán lưới lệnh DCA co giãn trong Robot MQL5. Khoảng biến động thực tế ($TR$) tại nến $t$ và chỉ số $ATR$ chu kỳ 14 được tính toán theo công thức:

$$TR_t = \max \left( High_t - Low_t, \, |High_t - Close_{t-1}|, \, |Low_t - Close_{t-1}| \right)$$

$$ATR_{14, t} = \frac{ATR_{14, t-1} \times 13 + TR_t}{14}$$

Trong đó:
–  $High_t, Low_t$: Mức giá cao nhất và thấp nhất của cây nến tại bước thời gian $t$;
–  $Close_{t-1}$: Mức giá đóng cửa của cây nến liền kề trước đó (bước thời gian $t-1$);
–  $TR_t$: Biên độ dao động thực tế (True Range) phản ánh khoảng giá thực chiến lớn nhất tính cả khoảng nhảy giá (Gap);
–  $ATR_{14, t}$: Giá trị trung bình động làm mượt hàm mũ của biên độ dao động thực tế theo chu kỳ 14 nến.

Mức độ đóng góp của Top 15 đặc trưng dừng nhân quả trích xuất từ mô hình đã huấn luyện được thể hiện trực quan trên Hình 2.1:

![Hình 2.1: Top 15 đặc trưng dừng nhân quả có độ quan trọng cao nhất trên XAU/USD H4](hinh_anh/review_feature_importance.png)

Hình 2.1 được tính từ thành phần Random Forest của tổ hợp CPU tái huấn luyện ngày 05/12/2026. Độ quan trọng được cộng trên năm nhóm thống kê của mỗi đặc trưng rồi chuẩn hóa tổng bằng 100%. Đây là độ quan trọng nội tại của cây, không phải giải thích của mạng CNN-BiGRU và không chứng minh quan hệ nhân quả hoặc lợi thế giao dịch.

---

## 2.2 Các mô hình học sâu và so khớp mẫu hình

### 2.2.1 Mạng nơ-ron tích chập một chiều (1D-CNN)
Mạng tích chập một chiều (1D-CNN) là giải pháp hiệu quả để trích xuất các mẫu hình nến cục bộ (Local Candle Patterns) từ dữ liệu chuỗi thời gian đa biến.

Phép tích chập 1D thực hiện trượt một bộ lọc (Kernel) kích thước $(k, d)$ dọc theo trục thời gian:

$$y_t = \text{ReLU} \left( \sum_{i=0}^{k-1} W_i \cdot x_{t+i} + b \right)$$

Trong đó:
–  $x_{t+i} \in \mathbb{R}^d$: Vector đặc trưng dừng nhân quả tại bước thời gian $t+i$ ($d = 24$ đặc trưng tài chính);
–  $W_i \in \mathbb{R}^{m \times d}$: Ma trận trọng số của bộ lọc tích chập tại vị trí trượt thứ $i$;
–  $k$: Kích thước cửa sổ trượt của bộ lọc tích chập (Kernel Size, trong đề tài chọn $k = 3$);
–  $b \in \mathbb{R}^m$: Vector hệ số chệch (Bias) của tầng tích chập;
–  $\text{ReLU}(z) = \max(0, z)$: Hàm kích hoạt phi tuyến tính giúp mạng học các quan hệ phi tuyến;
–  $y_t \in \mathbb{R}^m$: Vector đặc trưng cục bộ đầu ra ($m = 48$ bộ lọc ở lớp đầu và $m = 32$ bộ lọc ở lớp thứ hai).

Nhờ cơ chế chia sẻ trọng số (Weight Sharing) và tính bất biến tịnh tiến cục bộ (Local Translation Invariance), tầng 1D-CNN tự động nhận diện các hình thái nến đảo chiều quan trọng (như nến Pinbar rút râu, nến nhấn chìm Engulfing) mà không làm bùng nổ số lượng tham số cần huấn luyện.

### 2.2.2 Mạng hồi quy có cổng hai chiều (BiGRU)
Để mô hình hóa sự phụ thuộc thời gian dài hạn mà không gặp phải hiện tượng triệt tiêu đạo hàm, đề tài lựa chọn kiến trúc **GRU (Gated Recurrent Unit)** [2] thay vì LSTM truyền thống, bởi GRU tinh gọn hơn (giảm 25% tham số), tốc độ huấn luyện nhanh và giảm thiểu rủi ro quá khớp trên tập dữ liệu chuỗi tài chính.

Cơ chế điều khiển dòng thông tin của đơn vị GRU tại mỗi bước thời gian $t$ được định nghĩa qua các cổng và trạng thái sau:

–  **Cổng cập nhật (Update Gate):** Quyết định tỷ lệ thông tin từ trạng thái trước cần được duy trì:
$$z_t = \sigma(W_z x_t + U_z h_{t-1} + b_z)$$

–  **Cổng đặt lại (Reset Gate):** Xác định mức độ thông tin từ trạng thái quá khứ cần được loại bỏ:
$$r_t = \sigma(W_r x_t + U_r h_{t-1} + b_r)$$

–  **Trạng thái ẩn ứng viên (Candidate Hidden State):** Kết hợp vector đầu vào mới và thông tin quá khứ đã được lọc qua cổng đặt lại:
$$\tilde{h}_t = \tanh\left(W_h x_t + U_h (r_t \odot h_{t-1}) + b_h\right)$$

–  **Vector trạng thái ẩn chính thức (Hidden State):** Tuyến tính hóa giữa trạng thái cũ và ứng viên mới theo cổng $z_t$:
$$h_t = (1 - z_t) \odot h_{t-1} + z_t \odot \tilde{h}_t$$

Trong các phương trình trên: $x_t \in \mathbb{R}^{32}$ là đặc trưng đầu vào từ tầng 1D-CNN; $h_{t-1}, h_t \in (-1, 1)^{32}$ là trạng thái ẩn; $z_t, r_t \in (0, 1)^{32}$ là cổng cập nhật và cổng đặt lại; $W_*, U_*, b_*$ là các ma trận trọng số và hệ số chệch; $\sigma(\cdot), \tanh(\cdot)$ là hàm kích hoạt; và $\odot$ là phép nhân từng phần tử (Hadamard).

Trên một cửa sổ trượt $T = 50$ nến H4, kiến trúc **BiGRU (Bidirectional GRU)** xem xét chuỗi theo cả hai chiều thuận (từ quá khứ đến hiện tại) và nghịch (từ hiện tại về quá khứ) để tạo ra vector trạng thái tổng hợp $H_t$:

$$H_t = [\overrightarrow{h}_t \,\|\, \overleftarrow{h}_t] = [\overrightarrow{\text{GRU}}(x_t, \vec{h}_{t-1}) \,\|\, \overleftarrow{\text{GRU}}(x_t, \overleftarrow{h}_{t+1})]$$

Trong đó:
–  $\overrightarrow{h}_t \in \mathbb{R}^{32}$: Trạng thái ẩn của chuỗi theo chiều thời gian xuôi (từ quá khứ tới hiện tại);
–  $\overleftarrow{h}_t \in \mathbb{R}^{32}$: Trạng thái ẩn của chuỗi theo chiều thời gian ngược (từ hiện tại về quá khứ);
–  $[\,\|\,]$: Phép ghép nối vector (Concatenation), tạo ra vector biểu diễn không gian ngữ cảnh 2 chiều $H_t \in \mathbb{R}^{64}$.

### 2.2.3 Cơ chế Chú ý đa đầu (Multi-Head Self-Attention)
Trong một chuỗi 50 nến, các cây nến biến động bước ngoặt (Breakout hoặc nến tin vĩ mô) có tầm ảnh hưởng lớn hơn nhiều so với các nến tích lũy nhỏ. Cơ chế Chú ý (Self-Attention) [3] cho phép mô hình tự động phân bổ trọng số tập trung vào những nến quan trọng này.

Ma trận trọng số chú ý được tính thông qua tích vô hướng chuẩn hóa giữa Truy vấn ($Q$), Khóa ($K$) và Giá trị ($V$):

$$\text{Attention}(Q, K, V) = \text{softmax}\left( \frac{Q K^T}{\sqrt{d_k}} \right) V$$

Trong đó:
–  $Q = H W_Q, K = H W_K, V = H W_V$: Lần lượt là ma trận Truy vấn (Query), Khóa (Key) và Giá trị (Value) được chiếu tuyến tính từ ma trận trạng thái ẩn $H \in \mathbb{R}^{T \times 64}$;
–  $d_k$: Kích thước không gian chiếu của khóa ($d_k = 16$), hệ số co tỷ lệ $\sqrt{d_k} = 4$ giúp ổn định gradient khi tính tích vô hướng $QK^T$;
–  $\text{softmax}(\cdot)$: Hàm chuẩn hóa ma trận trọng số chú ý để tổng xác suất trên mỗi hàng bằng 1;
–  $V$: Ma trận giá trị mang thông tin nến được nhân với ma trận trọng số chú ý để tạo ra biểu diễn tổng hợp.

Mô hình mở rộng sang kiến trúc **Multi-Head Attention** gồm $h = 4$ đầu chú ý song song kết hợp tầng kết nối tắt phần dư (Residual Connection) và chuẩn hóa tầng (LayerNorm):

$$\text{Output}_{\text{Attn}} = \text{LayerNorm}\left( H + \text{MultiHead}(H, H, H) \right)$$

Trong đó:
–  $\text{MultiHead}(H, H, H) = \text{Concat}(\text{head}_1, \dots, \text{head}_4) W_O$: Kết quả ghép nối từ 4 đầu chú ý độc lập chiếu qua ma trận trọng số $W_O$;
–  $\text{LayerNorm}(\cdot)$: Chuẩn hóa lớp trên từng mẫu dữ liệu kết hợp cơ chế cộng tắt phần dư ($H + \dots$), giúp đồ thị tính toán không bị suy thoái khi đi qua mạng sâu.

### 2.2.4 Mô hình đề xuất CNN-BiGRU-Attention
Mô hình đề xuất **CNN-BiGRU-Attention** tích hợp điểm mạnh của cả ba cơ chế trên thành một đường ống luồng tensor liền mạch:
–  **Khối Dual Conv1D:** Conv1D (48 bộ lọc, kernel=3) $\rightarrow$ BatchNorm $\rightarrow$ Conv1D (32 bộ lọc, kernel=3) $\rightarrow$ BatchNorm $\rightarrow$ MaxPooling1D(2) $\rightarrow$ Dropout(0.25).
–  **Khối BiGRU:** 32 units xử lý chuỗi hai chiều $\rightarrow$ Dropout(0.25).
–  **Khối Multi-Head Attention:** 4 heads (`key_dim=16`) kết hợp cộng tắt phần dư (`Add`) và chuẩn hóa lớp (`LayerNorm`).
–  **Tầng nén & Phân loại:** GlobalAveragePooling1D nén chuỗi thời gian, đi qua Dense(32) $\rightarrow$ Dropout(0.25) $\rightarrow$ Dense(16) $\rightarrow$ Dense(3, Softmax) để xuất ra phân phối xác suất 3 lớp: $[P(\text{HOLD}), P(\text{BUY}), P(\text{SELL})]$.

Để khắc phục hiện tượng mất cân bằng nhãn (lớp HOLD chiếm đa số), mô hình sử dụng hàm mất mát Categorical Cross-Entropy có trọng số phạt nghịch đảo tần suất lớp (Class Weights):

$$\mathcal{L}_{cw} = - \sum_{c=1}^{3} w_c \cdot y_c \cdot \log(\hat{y}_c), \quad w_c = \frac{N_{\text{total}}}{3 \times N_c}$$

Trong đó:
–  $c \in \{1, 2, 3\}$: Chỉ số tương ứng với 3 lớp quyết định ($c=1$: HOLD, $c=2$: BUY, $c=3$: SELL);
–  $y_c \in \{0, 1\}$: Nhãn nhị phân thực tế của mẫu (dạng mã hóa One-Hot Encoding);
–  $\hat{y}_c \in (0, 1)$: Xác suất dự báo của mô hình đối với lớp $c$ xuất ra từ tầng Softmax cuối cùng;
–  $N_{\text{total}}$: Tổng số lượng mẫu trong tập huấn luyện;
–  $N_c$: Số lượng mẫu thực tế thuộc về lớp $c$;
–  $w_c$: Trọng số phạt của lớp $c$, lớp nào có tần suất xuất hiện ít hơn (như BUY/SELL) sẽ được gán trọng số $w_c$ lớn hơn để cân bằng gradient.

Luồng biến đổi kích thước tensor từ đầu vào `(50, 24)` qua 5 khối xử lý tới xác suất 3 lớp `[HOLD, BUY, SELL]` được trực quan hóa trên Hình 2.2 (đường nét đứt phía trên thể hiện kết nối tắt phần dư `Residual Add + LayerNorm` giúp ổn định quá trình lan truyền ngược):

![Hình 2.2: Sơ đồ kiến trúc mô hình học sâu CNN-BiGRU-Multi-Head Attention](hinh_anh/clean_neural_architecture.png)

### 2.2.5 Thuật toán so khớp mẫu hình (KNN Pattern Matcher)
Bên cạnh mô hình học máy/học sâu, hệ thống kết hợp thuật toán so khớp mẫu hình dựa trên nguyên lý hình thái biến động giá trong quá khứ có xu hướng lặp lại về mặt cấu trúc tương đối.

Để loại bỏ hoàn toàn sự chênh lệch mức giá tuyệt đối giữa các giai đoạn lịch sử, cửa sổ $K = 50$ nến H4 hiện tại $P = [p_1, p_2, \dots, p_K]$ và các cửa sổ lịch sử $Q_j$ được chuyển về quỹ đạo biến động tương đối xuất phát từ gốc $0$:

$$\bar{p}_i = \frac{p_i}{p_1} - 1, \quad \forall i \in \{1, 2, \dots, K\}$$

Độ tương đồng hình thái sóng giá được đo lường bằng độ đo góc Cosine (Cosine Similarity):

$$\text{Sim}(\bar{P}, \bar{Q}_j) = \frac{\bar{P} \cdot \bar{Q}_j}{\|\bar{P}\|_2 \cdot \|\bar{Q}_j\|_2} = \frac{\sum_{i=1}^{K} \bar{p}_i \bar{q}_{j,i}}{\sqrt{\sum_{i=1}^{K} \bar{p}_i^2} \sqrt{\sum_{i=1}^{K} \bar{q}_{j,i}^2}}$$

Trong đó:
–  $P = [p_1, p_2, \dots, p_K]$: Chuỗi giá đóng cửa của cửa sổ $K = 50$ nến H4 hiện tại;
–  $Q_j = [q_{j,1}, q_{j,2}, \dots, q_{j,K}]$: Chuỗi giá đóng cửa của cửa sổ lịch sử thứ $j$ trong kho dữ liệu 3.500 nến quá khứ;
–  $\bar{p}_i, \bar{q}_{j,i}$: Tỷ lệ thay đổi giá tương đối tại bước thứ $i$ so với nến mở đầu cửa sổ, đảm bảo bất biến hoàn toàn theo thang giá;
–  $\|\bar{P}\|_2 = \sqrt{\sum_{i=1}^K \bar{p}_i^2}$: Chuẩn Euclid bậc hai (L2-norm) của vector quỹ đạo giá hiện tại;
–  $\text{Sim}(\bar{P}, \bar{Q}_j) \in [-1.0, 1.0]$: Độ tương đồng góc Cosine giữa hai quỹ đạo sóng.

Thuật toán trích xuất Top 5 kịch bản lịch sử có độ tương đồng Cosine cao nhất và tổng hợp biến động thực tế của $H = 4$ nến tiếp theo để tính độ lệch xác suất (`pattern_bias`) bổ trợ cho mô hình chính. Hình 2.3 minh họa đường sóng xanh dương (50 nến hiện tại) khớp sát với mẫu lịch sử nét đứt (`Cosine Sim = 0.96`), từ đó vùng tô xanh lá phía bên phải dự phóng xu hướng 4 nến kế tiếp:

![Hình 2.3: Nguyên lý so khớp quỹ đạo chuỗi thời gian Cosine Similarity (K = 50)](hinh_anh/clean_pattern_matching.png)

---

## 2.3 Xử lý ngôn ngữ tự nhiên trong phân tích tin tức

### 2.3.1 Mô hình ngôn ngữ FinBERT và Từ điển VADER
Hệ thống ưu tiên nhánh FinBERT khi có thư viện và trọng số phù hợp; nếu không có, sử dụng VADER mở rộng hoặc bộ quy tắc. Bảng 2.2 ghi các trọng số thực tế của từ điển và cụm từ theo hướng tác động lên vàng. Đây là tham số heuristic của phần mềm, không phải hệ số tác động kinh tế được ước lượng từ dữ liệu.

**Bảng 2.2: Bảng trọng số từ khóa kinh tế vĩ mô trong hệ thống**

| Từ khóa kinh tế vĩ mô | Nhóm tác động | Trọng số tác động | Ý nghĩa thực tế |
| :--- | :---: | :---: | :--- |
| `hawkish` | Từ trong VADER mở rộng | -2,2 | Thiên hướng bất lợi cho vàng |
| `dovish` | Từ trong VADER mở rộng | +2,2 | Thiên hướng thuận lợi cho vàng |
| `rate hike` / `rate cut` | Cụm từ bổ sung | -2,5 / +2,5 | Cộng thêm 0,25 lần trọng số cụm từ vào điểm VADER |
| `geopolitical tension` | Cụm từ bổ sung | +2,2 | Điểm theo hướng trú ẩn; còn qua bước căn chỉnh ngữ cảnh |
| `crisis` / `war` | Từ trong VADER mở rộng | +2,0 / +2,5 | Điểm từ điển trước chuẩn hóa và căn chỉnh |

### 2.3.2 Thuật toán đảo chiều cảm xúc vĩ mô và Lá chắn News Shield
Do tin tức kinh tế Mỹ tích cực làm USD tăng nhưng lại tạo áp lực giảm lên Vàng, hệ thống áp dụng quy tắc đảo chiều cảm xúc:

$$\text{Sentiment}_{\text{Final}}(XAU) = 
\begin{cases} 
- \text{Score}_{USD} & \text{với tin tức kinh tế Mỹ (FED, CPI, Non-Farm, GDP)} \\
+ \text{Score}_{\text{SafeHaven}} & \text{với tin tức địa chính trị, chiến tranh, khủng hoảng} \\
0 & \text{với tin tức trung tính hoặc không liên quan}
\end{cases}$$

Trong đó:
–  $\text{Score}_{USD} \in [-1.0, +1.0]$: Điểm sắc thái tin tức kinh tế vĩ mô của Mỹ do mô hình FinBERT và từ điển VADER trích xuất;
–  Hệ số $-1.0$: Hệ số nghịch pha phản ánh quy luật kinh tế: khi USD mạnh lên thì giá trị của Vàng chịu áp lực điều chỉnh giảm và ngược lại;
–  $\text{Score}_{\text{SafeHaven}} \in [0, +1.0]$: Điểm sắc thái rủi ro toàn cầu kích hoạt nhu cầu mua Vàng làm tài sản trú ẩn an toàn;
–  $\text{Sentiment}_{\text{Final}}(XAU) \in [-1.0, +1.0]$: Điểm cảm xúc định lượng cuối cùng được hệ thống tích hợp vào mô hình ra quyết định.

Điểm cảm xúc $\text{Sentiment}_{\text{Final}}$ được tích hợp trực tiếp vào tầng quyết định; khi phát hiện tin Đỏ sắp công bố trong vòng $\pm 30$ phút, lá chắn `News Shield` sẽ ép tín hiệu về `NEUTRAL` và gửi cảnh báo sớm về Telegram. Toàn bộ luồng xử lý tin tức 4 bước được trực quan hóa trên Hình 2.4:

![Hình 2.4: Luồng phân tích cảm xúc tin tức vĩ mô và lá chắn News Shield cho XAU/USD](hinh_anh/hinh_2_4_nlp_news_shield.png)

---

## 2.4 Nền tảng MetaTrader 5 và cơ chế giao tiếp liên tiến trình

### 2.4.1 Nền tảng MetaTrader 5 và ngôn ngữ MQL5
**MetaTrader 5 (MT5)** cung cấp môi trường khớp lệnh độ trễ mili-giây và ngôn ngữ hướng đối tượng **MQL5** (tương đồng C++) [7]. Robot giao dịch của đề tài được tổ chức thành 7 phân hệ độc lập xoay quanh lớp `CGridManager` và bộ đệm vị thế `PosCache` *(chi tiết kiến trúc và luồng xử lý từng tick được trực quan hóa tại Hình 3.14 – Chương 3)*.

### 2.4.2 Cơ chế giao tiếp liên tiến trình (IPC) và kết nối đa cổng
Tiến trình phân tích AI chạy trên Python và Robot thực thi lệnh chạy trên MetaTrader 5 hoạt động độc lập trong hai không gian bộ nhớ riêng biệt. Hệ thống thiết lập song song 2 cơ chế kết nối:
1. **Cầu nối tệp nguyên tử (`Atomic File IPC`):** Python ghi dữ liệu ra tệp tạm rồi hoán đổi nguyên tử (`os.replace`) vào thư mục dùng chung Common/Files của MetaTrader 5 theo định dạng chuỗi phẳng tối giản để MQL5 đọc và phân tách; độ trễ IPC chưa được đo riêng:
   `SIGNAL,CONFIDENCE,UNIX_TIMESTAMP` *(ví dụ: `SHORT_POSITION_ON,0.7240,1796358000`)*.
   Đồng thời, bản ghi kiểm toán chi tiết dạng JSON và bảng `signal_logs` trong SQLite vẫn được lưu song song ở phía máy chủ Python.
2. **Kết nối API trực tiếp và Cầu nối HTTP (`MT5 Gateway`):** Hỗ trợ truy vấn nến, đồng bộ tài khoản thời gian thực và gửi lệnh trực tiếp qua thư viện `MetaTrader5` Python API (cục bộ) hoặc giao thức REST API (tới VPS từ xa).

Mỗi khi đọc tín hiệu IPC, Robot MQL5 kiểm tra độ trễ thời gian $\Delta T = T_{\text{current}} - T_{\text{signal}}$. Nếu $\Delta T > 4\text{ giờ}$ (`14.400` giây) hoặc kênh tín hiệu gián đoạn, Robot tự động kích hoạt cơ chế **Watchdog Timeout**, cảnh báo trạng thái quá hạn trên Dashboard và ngừng mở chu kỳ mới theo tín hiệu cũ để bảo toàn vốn.

---

## 2.5 Thuật toán quản lý vốn và phòng ngừa rủi ro

### 2.5.1 Giới hạn của dự báo và vai trò của quản lý vốn
Thị trường tài chính là một hệ thống ngẫu nhiên bán hiệu quả, thường xuyên xuất hiện các sự kiện đột biến không thể dự báo chính xác 100%. Một hệ thống giao dịch tự động không thể chỉ phụ thuộc vào độ chính xác của mô hình học máy mà yếu tố quyết định sự tồn tại lâu dài là **thuật toán quản lý vốn và kiểm soát rủi ro**.

Triết lý của hệ thống: **AI định hướng xu hướng vĩ mô — Thuật toán quản lý vốn lưới ma trận bảo vệ tài khoản và khai thác lợi nhuận vi mô**.

### 2.5.2 Thuật toán lưới DCA co giãn theo ATR
Chiến lược trung bình giá (DCA) truyền thống sử dụng bước giá cố định (ví dụ: cách nhau 20 points). Khi thị trường xuất hiện bão giá biến động hàng trăm USD, việc nhồi lệnh dày đặc sẽ nhanh chóng làm cạn kiệt tiền ký quỹ dẫn đến cháy tài khoản.

Hệ thống VQuant giảm mức tập trung lệnh khi biến động tăng bằng thuật toán **Lưới DCA co giãn theo biến động ATR**; rủi ro thua lỗ vẫn tồn tại:

#### 1. Ma trận bước giá thích nghi theo 4 chế độ biến động ATR
Thay vì dùng một bước giá cố định, lớp `CGridManager` đánh giá tỷ số biến động $r = \frac{ATR_{14, \text{current}}}{ATR_{\text{threshold}}}$ để phân loại thị trường thành 4 chế độ và tự động co giãn khoảng cách bước lưới cơ sở $D_{\text{tier}}$ của tầng hiện tại:

$$D_{\text{adaptive}} = \begin{cases} 0.9 \times D_{\text{tier}} & \text{khi } r < 0.5 \text{ (Biến động thấp — nén nhẹ lưới)} \\ 1.0 \times D_{\text{tier}} & \text{khi } 0.5 \le r < 1.0 \text{ (Biến động bình thường)} \\ \max(1.2, \, 0.75 \times \alpha) \times D_{\text{tier}} & \text{khi } 1.0 \le r < 1.5 \text{ (Biến động cao — giãn vừa)} \\ \max(1.5, \, \alpha) \times D_{\text{tier}} & \text{khi } r \ge 1.5 \text{ (Bão giá cực đoan — giãn tối đa)} \end{cases}$$

Trong đó:
–  $D_{\text{tier}}$: Khoảng cách lưới cơ sở của tầng hiện tại trong ma trận 6 tầng (`Matrix_Grid_Distances`);
–  $ATR_{14, \text{current}}$: Độ biến động thực tế trung bình chu kỳ 14 trên khung M15 tại thời điểm xét;
–  $ATR_{\text{threshold}}$: Ngưỡng cảnh báo bão biến động (`ATR_Threshold_Points`);
–  $\alpha$: Hệ số nhân giãn lưới khi có bão giá (`ATR_Grid_Multiplier`, mặc định $\alpha = 2.0$).

#### 2. Phân bổ khối lượng theo Ma trận 6 tầng có trần an toàn (`Tier Volume Cap`)
Thay vì nhân đôi khối lượng vô hạn như chiến lược Martingale cổ điển, hệ thống chia chu kỳ DCA thành $6$ tầng cấu hình tường minh. Mỗi tầng thứ $k \in \{1, \dots, 6\}$ quy định khối lượng vào lệnh chuẩn $\text{StartLot}_k$ (ví dụ: $0.01, 0.02, 0.03, 0.04, 0.05, 0.07$ lot) và trần tổng khối lượng tối đa của tầng đó $\text{VolumeCap}_k$. Khi tổng khối lượng lũy kế vượt hết các tầng của chu kỳ tối đa, `CGridManager` tự động khóa không mở thêm lệnh DCA mới để bảo vệ mức ký quỹ (`Margin Level`).

#### 3. Điểm hòa vốn tổng hòa (Consolidated Break-Even Target)
Thay vì chốt lời từng lệnh đơn lẻ, thuật toán tính toán mức giá hòa vốn bình quân gia quyền của toàn bộ rổ lệnh:

$$P_{\text{BreakEven}} = \frac{\sum_{i=1}^{m} \text{Lot}_i \times \text{OpenPrice}_i}{\sum_{i=1}^{m} \text{Lot}_i}$$

Trong đó:
–  $m$: Tổng số lượng lệnh đang mở trong chu kỳ hiện tại (số lệnh không đồng nhất với số tầng lưới);
–  $\text{Lot}_i$: Khối lượng giao dịch của lệnh thứ $i$;
–  $\text{OpenPrice}_i$: Mức giá khớp thực tế của lệnh thứ $i$;
–  $P_{\text{BreakEven}}$: Mức giá hòa vốn tổng hợp bình quân gia quyền của toàn bộ rổ lệnh; khi giá thị trường hồi về mức này, tổng lợi nhuận thả nổi của chu kỳ cân bằng về mức 0.

Mức chốt lời tổng thể được dời về: $P_{\text{TP}} = P_{\text{BreakEven}} \pm \Delta_{\text{Target}}$ (với $\Delta_{\text{Target}}$ là khoảng thặng dư lợi nhuận mục tiêu). Khả năng đóng rổ có lãi phụ thuộc khối lượng, biên độ hồi giá, spread, swap và giá khớp; không có tỷ lệ hồi cố định bảo đảm lợi nhuận dương.

Nguyên lý giãn bước lưới theo ATR và kéo đường chốt lời chung (`Break-even` nét đứt đỏ và mục tiêu chốt lời toàn rổ nét chấm xanh) khi giá hồi phục ngắn được minh họa trực quan trên Hình 2.5:

![Hình 2.5: Nguyên lý quản lý vốn lưới DCA co giãn theo ATR và tối ưu điểm hòa vốn](hinh_anh/clean_dca_grid_mechanism.png)

### 2.5.3 Cơ chế quản lý hai giỏ lệnh độc lập và Ngắt mạch bảo vệ vốn (`Circuit Breaker`)
Trên nền tảng tài khoản Hedge của MetaTrader 5, hệ thống thiết lập 3 lớp chốt chặn bảo vệ vốn thực chiến:
1. **Quản lý tách biệt hai giỏ Mua/Bán và Khóa chiều theo AI (`AI Directional Lock`):** Giỏ lệnh `BUY` và giỏ lệnh `SELL` được tính toán điểm hòa vốn, khối lượng và mục tiêu chốt lời `Basket TP` hoàn toàn độc lập. Khi chế độ lọc AI (`Enable_AI_Bridge`) được kích hoạt, hệ thống chỉ cho phép khởi tạo giỏ lệnh mới thuận theo chiều dự báo có độ tin cậy vượt ngưỡng (`AI_Min_Confidence = 55%`), hạn chế mở giỏ mới ngược tín hiệu; các lệnh DCA của giỏ hiện hữu vẫn có thể tiếp tục.
2. **Ngắt mạch cắt lỗ bất đồng bộ (`Async Batch DD Cutoff`):** Tại mỗi tick giá, hệ thống giám sát tỷ lệ sụt giảm vốn thả nổi:
   $$DD_t = \frac{\text{Balance}_t - \text{Equity}_t}{\text{Balance}_t} \times 100\%$$
   Khi $DD_t \ge \text{DD\_Cutoff\_Percent}$ (cấu hình 20% trên Web hoặc 35% trên Robot MT5), hệ thống lập tức bật chế độ gửi lệnh bất đồng bộ (`Async Mode`) để đóng đồng loạt toàn bộ vị thế đang mở chỉ trong một chu kỳ mạng, bảo toàn phần vốn còn lại.
3. **Tự động tạm dừng theo ngưỡng Lãi/Lỗ và Biên độ giá (`Auto-OFF Guard`):** Hỗ trợ tự động tạm dừng mở lệnh mới khi đạt mục tiêu lợi nhuận trong ngày hoặc khi giá vượt ra ngoài vùng biên độ an toàn đã định trước.

---

## 2.6 Các độ đo đánh giá hệ thống

### 2.6.1 Độ đo đánh giá mô hình học máy
Từ ma trận nhầm lẫn (Confusion Matrix) cho bài toán phân loại 3 lớp (BUY, HOLD, SELL), hệ thống sử dụng chỉ số **Macro F1-Score** làm thước đo trung tâm để đánh giá độ chính xác cân bằng giữa các lớp:

$$\text{Macro } F1 = \frac{1}{3} \sum_{c=1}^{3} \left( 2 \times \frac{\text{Precision}_c \times \text{Recall}_c}{\text{Precision}_c + \text{Recall}_c} \right)$$

Trong đó:
–  $\text{Precision}_c = \frac{TP_c}{TP_c + FP_c}$: Độ chính xác dự báo của lớp $c$, đo lường tỷ lệ các lần dự báo tín hiệu đúng trên tổng số lần phát tín hiệu;
–  $\text{Recall}_c = \frac{TP_c}{TP_c + FN_c}$: Độ bao phủ của lớp $c$, đo lường tỷ lệ bắt trúng cơ hội giao dịch thực tế trên thị trường;
–  $\text{Macro } F1$: Trung bình cộng chỉ số F1 của cả 3 lớp (BUY, HOLD, SELL), gán trọng số bình đẳng giữa các lớp nhằm đánh giá công bằng năng lực dự báo mà không bị chi phối bởi lớp chiếm đa số.

Ý nghĩa đánh giá: 33,33% chỉ là Accuracy kỳ vọng khi chọn đều ba lớp. Khi phân bố nhãn không cân bằng, cần thêm baseline chọn lớp phổ biến từ Train và kiểm định có xét phụ thuộc thời gian. Accuracy cao hơn 33,33% chưa đủ chứng minh ý nghĩa thống kê hoặc khả năng sinh lời.

### 2.6.2 Độ đo đánh giá hiệu quả tài chính
Hệ thống sử dụng hai chỉ số định lượng tài chính cốt lõi để đo lường mức độ tương quan giữa lợi nhuận và rủi ro:

–  **Mức sụt giảm tài khoản tối đa (Maximum Drawdown - MDD):**
   $$MDD = \max_{t} \left( \frac{\max_{0 \le \tau \le t}(Equity_\tau) - Equity_t}{\max_{0 \le \tau \le t}(Equity_\tau)} \right) \times 100\%$$

   Trong đó:
   –  $Equity_t$: Giá trị vốn ròng (Equity) của tài khoản tại thời điểm $t$;
   –  $\max_{0 \le \tau \le t}(Equity_\tau)$: Giá trị vốn ròng đỉnh cao nhất từng đạt được trong quá khứ tính đến thời điểm $t$;
   –  $MDD$: Mức sụt giảm tài sản lớn nhất tính từ đỉnh vốn, phản ánh rủi ro suy kiệt tài khoản cao nhất; MDD đo từ đỉnh Equity khác tỷ lệ lỗ thả nổi so với Balance dùng cho DD Cutoff; ngưỡng Cutoff không bảo đảm MDD luôn thấp hơn ngưỡng đó.

–  **Tỷ số Sharpe chuẩn hóa theo năm (Annualized Sharpe Ratio):** Đo lường lợi nhuận trung bình trên một đơn vị độ lệch chuẩn rủi ro của chuỗi vốn:
   $$\text{Sharpe Ratio} = \frac{\bar{r}}{\sigma_r} \times \sqrt{N_{\text{year}}}$$

   Trong đó:
   –  $\bar{r}$ và $\sigma_r$: Trung bình mẫu và độ lệch chuẩn của chuỗi tỷ suất sinh lời theo từng bước thời gian $r_t = (Equity_t - Equity_{t-1}) / Equity_{t-1}$;
   –  $N_{\text{year}}$: Số bước nến giao dịch quy đổi trong một năm (tương ứng khung thời gian kiểm thử). Tỷ số Sharpe $> 1.5$ phản ánh hiệu quả sinh lời ổn định trên mỗi đơn vị biến động rủi ro.

---

## 2.7 Công nghệ Web Portal, Cơ sở dữ liệu SQLite và Trợ lý LLM

Nhằm hiện thực hóa hệ thống hỗ trợ ra quyết định thành một phần mềm hoàn chỉnh có giao diện trực quan, lưu trữ bền vững và khả năng giải thích bằng ngôn ngữ tự nhiên, đồ án tích hợp thêm ba công nghệ nền tảng sau:
–  **FastAPI và kiến trúc REST API bất đồng bộ:** Framework Web hiệu năng cao của Python dựa trên chuẩn ASGI (`Uvicorn`) và kiểm tra kiểu dữ liệu tự động (`Pydantic`) [8], giúp phục vụ đồng thời các luồng dữ liệu nến thời gian thực, kiểm thử Backtest và điều khiển lệnh giao dịch.
–  **Cơ sở dữ liệu quan hệ nhúng SQLite:** Hệ quản trị cơ sở dữ liệu nhẹ, không cần máy chủ độc lập nhưng hỗ trợ đầy đủ giao dịch chuẩn ACID, khóa chính/khóa ngoại, phù hợp lưu trữ tài khoản người dùng, cấu hình rủi ro, danh sách cổng MT5, sổ lệnh `Paper Broker` và nhật ký kiểm toán tín hiệu `signal_logs`.
–  **Mô hình ngôn ngữ lớn (Large Language Models – LLM) chuẩn OpenAI-Compatible:** Cho phép hệ thống đóng gói trạng thái chỉ báo kỹ thuật hiện tại (giá, RSI, MACD, SuperTrend, vùng Hỗ trợ/Kháng cự) thành ngữ cảnh truy vấn gửi tới các nhà cung cấp LLM (DeepSeek, Gemini, OpenAI, Claude) để sinh phân tích thị trường dễ hiểu cho nhà giao dịch.

---

## 2.8 Kết luận chương 2

Trong Chương 2, đồ án đã trình bày toàn diện nền tảng lý thuyết và công nghệ áp dụng cho hệ thống VQuant:
–  Phân tích đặc điểm chuỗi thời gian của cặp XAU/USD, chuẩn hóa bảng 24 đặc trưng dừng nhân quả (`RobustScaler`) và chỉ báo xu hướng SuperTrend.
–  Xây dựng cơ sở lý thuyết toán học của mạng học sâu 1D-CNN, mạng hồi quy BiGRU, cơ chế Multi-Head Attention, mô hình kết hợp CNN-BiGRU-Attention và thuật toán so khớp mẫu hình Cosine Similarity.
–  Xây dựng phương pháp phân tích cảm xúc tin tức vĩ mô bằng mô hình Transformer FinBERT kết hợp từ điển VADER và thuật toán đảo chiều cảm xúc.
–  Làm rõ cấu trúc module hướng đối tượng MQL5 trên MetaTrader 5, cơ chế kết nối đa cổng MT5 và giao tiếp liên tiến trình IPC kèm cơ chế phòng thủ Watchdog Timeout.
–  Thiết lập nguyên lý quản lý vốn ma trận lưới DCA 6 tầng co giãn theo 4 chế độ biến động ATR, cơ chế khóa chiều theo AI và ngắt mạch cắt lỗ bất đồng bộ `DD Cutoff`, nền tảng Web FastAPI/SQLite, trợ lý LLM và các độ đo đánh giá Học máy lẫn Tài chính định lượng.

Toàn bộ cơ sở lý thuyết và công nghệ này là nền tảng trực tiếp để triển khai phần **Phân tích, thiết kế, cài đặt và đánh giá hệ thống** trong **Chương 3**.
