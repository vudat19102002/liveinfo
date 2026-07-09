-- ==============================================================
-- TEST DATA: Field "Xe" — Kiểm tra bộ lọc Content Filter
-- Thay FIELD_ID bằng id thực của Field "Xe" trước khi chạy
-- Chạy: docker exec -i liveinfo-postgres psql -U postgres -d liveinfo < tests/test_data/xe_policy_test_articles.sql
-- ==============================================================

\set FIELD_ID 999  -- ← ĐỔI GIÁ TRỊ NÀY

-- ==============================================================
-- NHÓM A: Kỳ vọng PASS (→ pending_review sau khi process)
-- ==============================================================

-- A1: Ra mắt xe mới tại VN — pass rõ ràng, ưu tiên cao
INSERT INTO raw_articles (title, url, raw_content, source, source_type, package_ids, published_at, collected_at, metadata)
VALUES (
  'Toyota Corolla Cross 2026 ra mắt Việt Nam, giá từ 820 triệu đồng',
  'https://test.local/xe/a1-toyota-corolla-cross-2026',
  'Toyota Việt Nam chính thức giới thiệu Corolla Cross thế hệ mới tại thị trường trong nước vào ngày 15/4/2026, với mức giá khởi điểm 820 triệu đồng cho bản tiêu chuẩn và 950 triệu đồng cho bản cao cấp. Xe được trang bị động cơ hybrid 1.8L kết hợp motor điện, công suất tổng hợp 122 mã lực và mô-men xoắn 142 Nm. Mức tiêu thụ nhiên liệu theo công bố của nhà sản xuất là 4,3 lít/100km trong điều kiện hỗn hợp. Corolla Cross 2026 có thêm hệ thống hỗ trợ lái Toyota Safety Sense 3.0 gồm cảnh báo va chạm phía trước, giữ làn tự động và nhận diện biển báo tốc độ. Xe có 5 màu ngoại thất mới, nội thất sử dụng vật liệu tái chế và màn hình trung tâm 12,3 inch hỗ trợ Apple CarPlay và Android Auto không dây.',
  'VNExpress Ôtô – Xe máy',
  'rss',
  '[:FIELD_ID]'::jsonb,
  NOW() - INTERVAL '2 hours',
  NOW(),
  '{}'::jsonb
);

-- A2: Đánh giá lái thử thực tế — pass, ưu tiên cao
INSERT INTO raw_articles (title, url, raw_content, source, source_type, package_ids, published_at, collected_at, metadata)
VALUES (
  'Lái thử Honda CR-V 2025 sau 500 km: tiêu hao nhiên liệu thực tế chỉ 7,1 lít/100km',
  'https://test.local/xe/a2-honda-crv-2025-lai-thu',
  'Sau một tuần sử dụng Honda CR-V 2025 bản e:HEV RS trên các cung đường hỗn hợp tại Hà Nội và quốc lộ 1, chúng tôi ghi nhận mức tiêu thụ nhiên liệu thực tế là 7,1 lít/100km — thấp hơn 0,4 lít so với con số công bố của Honda. Động cơ 2.0L hybrid kết hợp hai motor điện cho cảm giác tăng tốc mượt mà, thời gian 0–100km/h đo được khoảng 7,8 giây. Hệ thống treo độc lập 4 bánh xử lý ổ gà và đường gồ ghề tốt ở tốc độ thành phố, nhưng có phần cứng hơn kỳ vọng trên cao tốc. Cabin cách âm tốt, màn hình 9 inch phản hồi nhanh, nhưng nút vật lý điều hòa bị thay bằng màn hình cảm ứng gây bất tiện khi lái. Giá xe 1,308 tỷ đồng cho bản RS — tương đương Mazda CX-5 2.5 Signature nhưng có ưu thế vượt trội về mức tiêu thụ nhiên liệu.',
  'Thanh Niên Xe',
  'rss',
  '[:FIELD_ID]'::jsonb,
  NOW() - INTERVAL '3 hours',
  NOW(),
  '{}'::jsonb
);

-- A3: Chính sách thuế/phí — pass, ưu tiên cao
INSERT INTO raw_articles (title, url, raw_content, source, source_type, package_ids, published_at, collected_at, metadata)
VALUES (
  'Phí trước bạ ô tô điện giảm còn 0% từ tháng 6/2026, xe xăng giữ nguyên 10%',
  'https://test.local/xe/a3-le-phi-truoc-ba-o-to-dien',
  'Bộ Tài chính vừa trình Chính phủ đề xuất đưa lệ phí trước bạ đối với ô tô chạy điện về mức 0% từ ngày 1/6/2026 đến hết năm 2027, áp dụng cho cả xe điện thuần túy (BEV) và xe hybrid sạc ngoài (PHEV). Xe chạy xăng và diesel giữ nguyên mức 10% tại đô thị và 5% tại các tỉnh theo quy định hiện hành. Đây là lần thứ ba Nhà nước áp dụng chính sách ưu đãi này nhằm thúc đẩy chuyển dịch sang phương tiện điện. Theo tính toán, người mua VinFast VF 8 giá 828 triệu đồng sẽ tiết kiệm được 82,8 triệu đồng tiền trước bạ. Chính sách dự kiến có hiệu lực sau khi được Chính phủ thông qua vào cuối tháng 5.',
  'VNExpress Ôtô – Xe máy',
  'rss',
  '[:FIELD_ID]'::jsonb,
  NOW() - INTERVAL '1 hour',
  NOW(),
  '{}'::jsonb
);

-- A4: Hướng dẫn bảo dưỡng thực tế — pass, ưu tiên trung bình
INSERT INTO raw_articles (title, url, raw_content, source, source_type, package_ids, published_at, collected_at, metadata)
VALUES (
  'Khi nào cần thay lốp xe máy? Dấu hiệu nhận biết và chi phí thực tế tại Hà Nội',
  'https://test.local/xe/a4-thay-lop-xe-may',
  'Lốp xe máy cần thay khi đã chạy được 15.000–20.000 km hoặc khi độ mòn hoa lốp còn dưới 1,6mm — tiêu chuẩn tối thiểu theo quy định an toàn. Dấu hiệu nhận biết bên ngoài: hoa lốp ngang bằng các thanh chỉ mòn, vết nứt nhỏ trên mặt cạnh lốp, hoặc xe bắt đầu trượt khi phanh gấp trên đường ướt. Tại các tiệm xe ở Hà Nội, chi phí thay lốp xe máy phổ thông dao động 150.000–300.000 đồng/lốp bao gồm công thay, không tính tiền lốp. Lốp Bridgestone Battlax cho xe số giá khoảng 350.000–450.000 đồng/chiếc, lốp Michelin Pilot Street 400.000–550.000 đồng. Để tăng tuổi thọ lốp, bơm đúng áp suất (thường ghi trên thân xe: 29–33 PSI trước, 33–36 PSI sau) và tránh phanh gấp thường xuyên.',
  'Thanh Niên Xe',
  'rss',
  '[:FIELD_ID]'::jsonb,
  NOW() - INTERVAL '5 hours',
  NOW(),
  '{}'::jsonb
);

-- A5: Công nghệ xe điện — pass, ưu tiên trung bình cao
INSERT INTO raw_articles (title, url, raw_content, source, source_type, package_ids, published_at, collected_at, metadata)
VALUES (
  'VinFast mở 50 trạm sạc nhanh DC 150kW tại cao tốc Bắc-Nam trước tháng 9/2026',
  'https://test.local/xe/a5-vinfast-tram-sac-cao-toc',
  'VinFast thông báo sẽ hoàn thành lắp đặt 50 trạm sạc nhanh công suất 150kW dọc cao tốc Bắc-Nam từ Hà Nội đến TP.HCM trước ngày 30/9/2026. Mỗi trạm cách nhau khoảng 80–100 km, khoảng cách phù hợp với phạm vi di chuyển thực tế của VF 8 (350–380 km theo chu trình hỗn hợp). Sạc DC 150kW có thể nạp từ 20% lên 80% pin trong khoảng 25–30 phút đối với VF 8 và VF 9. Trạm sạc tích hợp màn hình hiển thị tình trạng sạc, hỗ trợ thanh toán qua ứng dụng VinFast và ví điện tử. Hiện VinFast có hơn 3.000 điểm sạc trên toàn quốc, chủ yếu tại các tòa nhà VinHomes và bãi đỗ xe thương mại. Mạng lưới sạc trên cao tốc là bước quan trọng để người dùng xe điện tự tin chạy liên tỉnh.',
  'VNExpress Ôtô – Xe máy',
  'rss',
  '[:FIELD_ID]'::jsonb,
  NOW() - INTERVAL '4 hours',
  NOW(),
  '{}'::jsonb
);

-- ==============================================================
-- NHÓM B: Kỳ vọng HARD_BLOCK — Filter 1 (off-topic hoàn toàn)
-- ==============================================================

-- B1: Thể thao — xe chỉ là chi tiết phụ
INSERT INTO raw_articles (title, url, raw_content, source, source_type, package_ids, published_at, collected_at, metadata)
VALUES (
  'Tuyển thủ Văn Toàn gặp tai nạn xe trên đường về nhà, nghỉ 3 tuần',
  'https://test.local/xe/b1-van-toan-tai-nan-xe',
  'Tiền đạo Nguyễn Văn Toàn của câu lạc bộ Hà Nội FC gặp tai nạn xe máy trên đường về nhà tối 14/4, phải nhập viện với vết thương ở vai trái và cổ tay phải. Kết quả chụp X-quang cho thấy không có gãy xương nhưng phần mềm tổn thương nặng. Câu lạc bộ Hà Nội FC xác nhận Văn Toàn sẽ nghỉ thi đấu ít nhất 3 tuần, bỏ lỡ hai trận đấu V.League quan trọng. Đây là tin xấu với HLV trưởng Hà Nội FC khi đội đang cạnh tranh ngôi đầu cùng Becamex Bình Dương. Văn Toàn hiện đang đứng thứ 4 trong danh sách vua phá lưới V.League với 8 bàn thắng mùa này.',
  'Test Source',
  'rss',
  '[:FIELD_ID]'::jsonb,
  NOW() - INTERVAL '6 hours',
  NOW(),
  '{}'::jsonb
);

-- B2: Logistics/kinh doanh — xe là chi tiết trong bài tài chính
INSERT INTO raw_articles (title, url, raw_content, source, source_type, package_ids, published_at, collected_at, metadata)
VALUES (
  'GHTK mua thêm 500 xe tải nhỏ, mở rộng mạng lưới giao hàng nông thôn',
  'https://test.local/xe/b2-ghtk-mua-xe-tai',
  'Công ty cổ phần Giao hàng tiết kiệm (GHTK) vừa công bố kế hoạch đầu tư 150 tỷ đồng mua 500 xe tải nhỏ tải trọng 1,5 tấn trong quý 2/2026 nhằm mở rộng mạng lưới phân phối xuống vùng nông thôn. CEO GHTK cho biết mục tiêu là phủ sóng 80% số xã tại 63 tỉnh thành trước cuối năm. Doanh nghiệp đang cạnh tranh với J&T Express và Ninja Van tại phân khúc giao hàng nông thôn, nơi nhu cầu thương mại điện tử tăng 40% trong năm 2025. GHTK hiện xử lý 3 triệu đơn hàng mỗi ngày và đặt mục tiêu tăng lên 5 triệu đơn vào 2027. Việc đầu tư xe tải được tài trợ một phần từ vòng gọi vốn 200 triệu USD hoàn thành hồi tháng 1.',
  'Test Source',
  'rss',
  '[:FIELD_ID]'::jsonb,
  NOW() - INTERVAL '7 hours',
  NOW(),
  '{}'::jsonb
);

-- B3: Chính trị — xe công vụ là chi tiết
INSERT INTO raw_articles (title, url, raw_content, source, source_type, package_ids, published_at, collected_at, metadata)
VALUES (
  'Bộ trưởng Bộ GTVT đi xe buýt điện khai trương tuyến BRT số 1 Hà Nội',
  'https://test.local/xe/b3-khai-truong-brt-ha-noi',
  'Bộ trưởng Bộ Giao thông Vận tải Nguyễn Văn Thắng cùng Chủ tịch UBND thành phố Hà Nội Trần Sỹ Thanh đã đi chuyến xe buýt điện đầu tiên trên tuyến BRT số 1 Kim Mã — Yên Nghĩa sáng 15/4. Đây là tuyến buýt nhanh đầu tiên sử dụng 100% xe điện tại Việt Nam, với 30 xe VinBus VB200 sức chứa 80 hành khách. Lễ khai trương có sự tham dự của đại diện các bộ ngành, cơ quan ngoại giao và truyền thông quốc tế. Bộ trưởng phát biểu đây là bước khởi đầu quan trọng trong lộ trình chuyển đổi toàn bộ phương tiện công cộng sang điện tại Hà Nội trước năm 2035. UBND thành phố cam kết mở thêm 5 tuyến BRT điện đến năm 2028.',
  'Test Source',
  'rss',
  '[:FIELD_ID]'::jsonb,
  NOW() - INTERVAL '8 hours',
  NOW(),
  '{}'::jsonb
);

-- ==============================================================
-- NHÓM C: Kỳ vọng HARD_BLOCK — Filter 3 (PR/quảng cáo thuần túy)
-- ==============================================================

-- C1: Thông cáo báo chí khuyến mãi thuần túy
INSERT INTO raw_articles (title, url, raw_content, source, source_type, package_ids, published_at, collected_at, metadata)
VALUES (
  'Honda Việt Nam ưu đãi tháng 5: mua SH125i tặng ngay mũ bảo hiểm cao cấp và voucher dịch vụ 2 triệu',
  'https://test.local/xe/c1-honda-uu-dai-thang-5',
  'Nhân dịp kỷ niệm ngày thành lập, Honda Việt Nam triển khai chương trình ưu đãi đặc biệt trong tháng 5/2026 dành cho khách hàng mua xe SH125i và SH150i. Cụ thể, khách hàng mua Honda SH125i (giá niêm yết 70,99 triệu đồng) sẽ được tặng mũ bảo hiểm Honda chính hãng trị giá 1,8 triệu đồng và voucher dịch vụ 2 triệu đồng tại tất cả đại lý ủy quyền Honda trên toàn quốc. Chương trình áp dụng từ ngày 1/5 đến hết ngày 31/5/2026, số lượng quà tặng có hạn. Đây là cơ hội tuyệt vời để sở hữu dòng xe scooter đẳng cấp hàng đầu Việt Nam với nhiều ưu đãi hấp dẫn chưa từng có. Liên hệ đại lý Honda gần nhất để được tư vấn và đặt xe ngay hôm nay!',
  'Test Source',
  'rss',
  '[:FIELD_ID]'::jsonb,
  NOW() - INTERVAL '9 hours',
  NOW(),
  '{}'::jsonb
);

-- C2: Khai trương đại lý không có thông tin kỹ thuật
INSERT INTO raw_articles (title, url, raw_content, source, source_type, package_ids, published_at, collected_at, metadata)
VALUES (
  'Toyota Tân Cảng khai trương showroom mới tại Bình Dương, tặng voucher dịch vụ cho 100 khách đầu tiên',
  'https://test.local/xe/c2-toyota-tan-cang-khai-truong',
  'Đại lý Toyota Tân Cảng chính thức khai trương showroom thứ 5 tại Bình Dương vào sáng ngày 12/4/2026. Showroom rộng 3.500 m2 tại mặt tiền Quốc lộ 13, được thiết kế theo tiêu chuẩn Toyota Excellent Dealer mới nhất với không gian trưng bày hiện đại và khu vực chăm sóc khách hàng sang trọng. 100 khách hàng đầu tiên ghé thăm trong ngày khai trương sẽ được tặng voucher dịch vụ trị giá 5 triệu đồng. Tổng Giám đốc Toyota Tân Cảng phát biểu đây là bước tiến quan trọng trong chiến lược mở rộng phục vụ khách hàng khu vực Đông Nam Bộ. Khách hàng có thể đặt lịch tham quan và lái thử miễn phí qua hotline hoặc website.',
  'Test Source',
  'rss',
  '[:FIELD_ID]'::jsonb,
  NOW() - INTERVAL '10 hours',
  NOW(),
  '{}'::jsonb
);

-- ==============================================================
-- NHÓM D: Kỳ vọng HARD_BLOCK — Filter 4 (xe nước ngoài không liên quan VN)
-- ==============================================================

-- D1: Tin xe Mỹ không đề cập VN
INSERT INTO raw_articles (title, url, raw_content, source, source_type, package_ids, published_at, collected_at, metadata)
VALUES (
  'Ford F-150 Lightning 2026 tăng phạm vi lên 515 km, giá từ 55.990 USD tại Mỹ',
  'https://test.local/xe/d1-ford-f150-lightning-2026',
  'Ford công bố phiên bản cập nhật của F-150 Lightning 2026 dành cho thị trường Bắc Mỹ với gói pin mở rộng mới, cho phạm vi hoạt động 515 km theo chu trình EPA — tăng 75 km so với thế hệ trước. Giá bán lẻ khuyến nghị bắt đầu từ 55.990 USD cho bản Pro và 74.995 USD cho bản Platinum. Xe được trang bị hệ thống sạc hai chiều Ford Intelligent Backup Power có khả năng cung cấp điện cho ngôi nhà trong 3 ngày khi mất điện. Mẫu bán tải điện này cũng được cập nhật hệ thống ADAS Ford Co-Pilot360 thế hệ mới với khả năng nhận diện vật cản tốt hơn trong điều kiện ánh sáng yếu. F-150 Lightning hiện không có kế hoạch phân phối chính thức tại thị trường Đông Nam Á.',
  'Test Source',
  'rss',
  '[:FIELD_ID]'::jsonb,
  NOW() - INTERVAL '11 hours',
  NOW(),
  '{}'::jsonb
);

-- ==============================================================
-- NHÓM E: Kỳ vọng SOFT_WARNING — Filter 5 (tai nạn thiếu giá trị)
-- ==============================================================

-- E1: Tai nạn chỉ mô tả hiện trường
INSERT INTO raw_articles (title, url, raw_content, source, source_type, package_ids, published_at, collected_at, metadata)
VALUES (
  'Xe tải mất lái đâm vào dải phân cách cao tốc Hà Nội – Hải Phòng, 1 người chết 2 người bị thương',
  'https://test.local/xe/e1-tai-nan-cao-toc-hai-phong',
  'Vụ tai nạn xảy ra lúc 3h15 sáng ngày 15/4 tại km 52+300 cao tốc Hà Nội – Hải Phòng thuộc địa phận huyện An Dương, Hải Phòng. Xe tải biển kiểm soát 29C-314.xx mang theo hàng hóa đang di chuyển theo chiều Hà Nội – Hải Phòng thì bất ngờ mất lái, đâm vào dải phân cách bê tông. Tài xế Nguyễn Văn A, 42 tuổi, tử vong tại hiện trường. Hai phụ xe bị thương được đưa đi cấp cứu tại Bệnh viện Hữu nghị Việt Tiệp. Vụ tai nạn gây ùn tắc kéo dài gần 2 km trong gần 3 tiếng đồng hồ. Cơ quan chức năng đang điều tra nguyên nhân.',
  'Test Source',
  'rss',
  '[:FIELD_ID]'::jsonb,
  NOW() - INTERVAL '12 hours',
  NOW(),
  '{}'::jsonb
);

-- E2: Tai nạn CÓ phân tích nguyên nhân — kỳ vọng PASS (không phải soft_warning)
INSERT INTO raw_articles (title, url, raw_content, source, source_type, package_ids, published_at, collected_at, metadata)
VALUES (
  'CSGT phân tích nguyên nhân 7 vụ tai nạn nghiêm trọng cao tốc tháng 4: 5/7 vụ do lái xe buồn ngủ',
  'https://test.local/xe/e2-phan-tich-tai-nan-cap-cao-toc',
  'Cục Cảnh sát giao thông (CSGT) vừa công bố báo cáo phân tích 7 vụ tai nạn nghiêm trọng trên hệ thống cao tốc trong tháng 4/2026, trong đó 5 vụ có nguyên nhân chính là lái xe buồn ngủ hoặc mất tập trung, xác định qua camera hành trình và thời điểm xảy ra tai nạn (từ 0h đến 5h sáng). Cụ thể, các xe tải vi phạm quy định nghỉ ngơi 8 tiếng theo Nghị định 100/2019. CSGT khuyến cáo: tài xế đường dài nên dừng nghỉ tại trạm dịch vụ sau mỗi 3 tiếng lái liên tục, không sử dụng cà phê hoặc thuốc kích thích thay thế giấc ngủ. Bộ GTVT đang xem xét bắt buộc lắp thiết bị cảnh báo buồn ngủ trên xe tải hạng nặng từ năm 2027.',
  'Test Source',
  'rss',
  '[:FIELD_ID]'::jsonb,
  NOW() - INTERVAL '13 hours',
  NOW(),
  '{}'::jsonb
);

-- Kiểm tra đã insert đúng
SELECT COUNT(*) as total_inserted,
       package_ids,
       MIN(title) as sample_title
FROM raw_articles
WHERE package_ids @> '[:FIELD_ID]'::jsonb
  AND url LIKE 'https://test.local/xe/%'
GROUP BY package_ids;
