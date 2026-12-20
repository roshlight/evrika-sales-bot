# Embedding geometry quality report

All distances and candidate flags use cosine in the original embedding space. PCA/UMAP are visual aids and are not used for neighbor measurements. Heuristic flags require human review; no source changes or deletions were made.

## text-embedding-3-large / A

108 chunks; 3072 dimensions. Near-duplicate pairs (cosine ≥ .95): 0. Exact text duplicate groups: 0.

Candidates require human review. Different topic labels do not establish a defect. Broad chunks: top 5% neighbor frequency and at least 3 neighbor topics. Cross-topic: at least 3 neighbor topics and 2 neighbors with a different ID prefix. No source content or vectors were removed or changed.

### Outliers

- LF012: mean top-5=0.6085; appearances=2; neighbors LF011: 0.6695, LF001: 0.6571, SA014: 0.5750, LF008: 0.5715, RX001: 0.5694
- LF024: mean top-5=0.6036; appearances=3; neighbors LF018: 0.6477, LF022: 0.6239, SA016: 0.6056, LF008: 0.5714, OP005: 0.5696
- OP006: mean top-5=0.5962; appearances=2; neighbors SA025: 0.6519, OP005: 0.6426, OP016: 0.5911, LF024: 0.5592, SA036: 0.5364
- OP011: mean top-5=0.6346; appearances=2; neighbors SA029: 0.7190, OP009: 0.6221, OP018: 0.6207, SA027: 0.6093, OP005: 0.6017
- OP016: mean top-5=0.6352; appearances=3; neighbors SA025: 0.7801, OP005: 0.6767, OP006: 0.5911, LF026: 0.5697, SA036: 0.5584
- RX002: mean top-5=0.5985; appearances=0; neighbors PR030: 0.6048, LF014: 0.6043, SA002: 0.6021, PR027: 0.5913, PR025: 0.5900

### Broad/common chunks

- LF008: mean top-5=0.7215; appearances=14; neighbors LF013: 0.7474, LF006: 0.7244, RX001: 0.7195, OP015: 0.7088, OP004: 0.7072
- OP004: mean top-5=0.7253; appearances=18; neighbors SA006: 0.7503, OP003: 0.7355, OP015: 0.7233, SA020: 0.7103, LF008: 0.7072
- PR001: mean top-5=0.8091; appearances=14; neighbors PR003: 0.8365, PR017: 0.8134, SA004: 0.8001, SA001: 0.7999, PR005: 0.7957
- PR003: mean top-5=0.8233; appearances=14; neighbors SA004: 0.9018, PR001: 0.8365, SA014: 0.8000, PR005: 0.7978, SA003: 0.7807
- PR012: mean top-5=0.8235; appearances=15; neighbors SA011: 0.8416, SA032: 0.8382, PR017: 0.8340, PR022: 0.8069, SA003: 0.7968
- SA003: mean top-5=0.7946; appearances=17; neighbors PR022: 0.8587, PR012: 0.7968, PR003: 0.7807, SA004: 0.7728, SA017: 0.7639

### Cross-topic neighborhoods

- LF006: mean top-5=0.7161; appearances=8; neighbors OP003: 0.7421, LF008: 0.7244, SA020: 0.7113, OP004: 0.7070, SA006: 0.6955
- LF007: mean top-5=0.6573; appearances=1; neighbors OP014: 0.6979, SA006: 0.6642, LF008: 0.6614, LF006: 0.6547, OP004: 0.6084
- LF008: mean top-5=0.7215; appearances=14; neighbors LF013: 0.7474, LF006: 0.7244, RX001: 0.7195, OP015: 0.7088, OP004: 0.7072
- LF009: mean top-5=0.6869; appearances=2; neighbors LF004: 0.7295, PR034: 0.7141, SA006: 0.6674, LF008: 0.6627, LF003: 0.6605
- LF010: mean top-5=0.6961; appearances=3; neighbors LF013: 0.7335, RX003: 0.7318, LF011: 0.6924, LF008: 0.6679, PR030: 0.6550
- LF012: mean top-5=0.6085; appearances=2; neighbors LF011: 0.6695, LF001: 0.6571, SA014: 0.5750, LF008: 0.5715, RX001: 0.5694
- LF014: mean top-5=0.6990; appearances=7; neighbors PR026: 0.7242, SA033: 0.7067, PR027: 0.7006, LF006: 0.6836, OP015: 0.6798
- LF022: mean top-5=0.6853; appearances=8; neighbors SA016: 0.7152, LF023: 0.6951, LF025: 0.6920, LF005: 0.6670, RX001: 0.6571
- LF023: mean top-5=0.6506; appearances=2; neighbors SA016: 0.7312, LF022: 0.6951, SA015: 0.6313, LF025: 0.6042, LF018: 0.5910
- LF024: mean top-5=0.6036; appearances=3; neighbors LF018: 0.6477, LF022: 0.6239, SA016: 0.6056, LF008: 0.5714, OP005: 0.5696
- LF025: mean top-5=0.6803; appearances=4; neighbors SA022: 0.7142, LF022: 0.6920, SA034: 0.6889, SA015: 0.6664, OP004: 0.6400
- LF026: mean top-5=0.6784; appearances=9; neighbors SA024: 0.6885, OP004: 0.6860, SA028: 0.6831, OP003: 0.6681, OP015: 0.6661
- OP001: mean top-5=0.7156; appearances=4; neighbors PR006: 0.7510, OP015: 0.7508, PR003: 0.7009, PR001: 0.6993, OP008: 0.6758
- OP002: mean top-5=0.6418; appearances=2; neighbors OP018: 0.7031, SA027: 0.6823, OP004: 0.6167, OP008: 0.6139, SA036: 0.5931
- OP003: mean top-5=0.7094; appearances=8; neighbors LF006: 0.7421, OP004: 0.7355, OP015: 0.7061, SA018: 0.6835, SA006: 0.6796
- OP004: mean top-5=0.7253; appearances=18; neighbors SA006: 0.7503, OP003: 0.7355, OP015: 0.7233, SA020: 0.7103, LF008: 0.7072
- OP005: mean top-5=0.6962; appearances=9; neighbors SA025: 0.7229, SA027: 0.7150, SA036: 0.7012, OP016: 0.6767, LF026: 0.6650
- OP006: mean top-5=0.5962; appearances=2; neighbors SA025: 0.6519, OP005: 0.6426, OP016: 0.5911, LF024: 0.5592, SA036: 0.5364
- OP008: mean top-5=0.6767; appearances=6; neighbors OP015: 0.7411, OP001: 0.6758, OP014: 0.6741, PR014: 0.6462, SA031: 0.6460
- OP009: mean top-5=0.6765; appearances=2; neighbors SA018: 0.8054, SA019: 0.6578, SA035: 0.6471, OP003: 0.6369, OP008: 0.6356
- OP011: mean top-5=0.6346; appearances=2; neighbors SA029: 0.7190, OP009: 0.6221, OP018: 0.6207, SA027: 0.6093, OP005: 0.6017
- OP014: mean top-5=0.6848; appearances=2; neighbors OP015: 0.7078, LF007: 0.6979, OP008: 0.6741, SA031: 0.6726, OP004: 0.6714
- OP015: mean top-5=0.7323; appearances=13; neighbors OP001: 0.7508, OP008: 0.7411, SA017: 0.7235, OP004: 0.7233, PR014: 0.7227
- OP016: mean top-5=0.6352; appearances=3; neighbors SA025: 0.7801, OP005: 0.6767, OP006: 0.5911, LF026: 0.5697, SA036: 0.5584
- OP018: mean top-5=0.6476; appearances=3; neighbors OP002: 0.7031, SA027: 0.6853, OP011: 0.6207, SA036: 0.6149, OP005: 0.6141
- PR001: mean top-5=0.8091; appearances=14; neighbors PR003: 0.8365, PR017: 0.8134, SA004: 0.8001, SA001: 0.7999, PR005: 0.7957
- PR002: mean top-5=0.7136; appearances=1; neighbors SA004: 0.7456, PR003: 0.7166, SA003: 0.7048, SA007: 0.7048, PR001: 0.6963
- PR003: mean top-5=0.8233; appearances=14; neighbors SA004: 0.9018, PR001: 0.8365, SA014: 0.8000, PR005: 0.7978, SA003: 0.7807
- PR004: mean top-5=0.7009; appearances=2; neighbors PR005: 0.7065, PR003: 0.7053, SA004: 0.7020, SA003: 0.6971, PR002: 0.6939
- PR012: mean top-5=0.8235; appearances=15; neighbors SA011: 0.8416, SA032: 0.8382, PR017: 0.8340, PR022: 0.8069, SA003: 0.7968
- PR013: mean top-5=0.7208; appearances=2; neighbors PR014: 0.7731, PR012: 0.7354, SA032: 0.7309, SA003: 0.6823, PR022: 0.6823
- PR014: mean top-5=0.7197; appearances=4; neighbors PR013: 0.7731, OP015: 0.7227, SA019: 0.7079, SA032: 0.6989, PR012: 0.6961
- PR016: mean top-5=0.7895; appearances=5; neighbors PR019: 0.8516, SA001: 0.8079, SA002: 0.7890, SA014: 0.7520, SA017: 0.7469
- PR017: mean top-5=0.7914; appearances=10; neighbors PR012: 0.8340, PR001: 0.8134, PR022: 0.7814, SA019: 0.7653, SA011: 0.7631
- PR019: mean top-5=0.7727; appearances=5; neighbors PR016: 0.8516, SA001: 0.7908, SA014: 0.7696, SA002: 0.7348, PR010: 0.7166
- PR020: mean top-5=0.7491; appearances=3; neighbors SA010: 0.7765, PR001: 0.7529, PR021: 0.7439, SA035: 0.7419, SA018: 0.7303
- PR021: mean top-5=0.7578; appearances=3; neighbors SA010: 0.7838, PR001: 0.7568, PR022: 0.7533, SA003: 0.7475, PR012: 0.7475
- PR022: mean top-5=0.7975; appearances=10; neighbors SA003: 0.8587, PR012: 0.8069, PR017: 0.7814, SA032: 0.7746, SA010: 0.7656
- PR027: mean top-5=0.7029; appearances=7; neighbors PR025: 0.7186, PR030: 0.7032, SA010: 0.7013, LF014: 0.7006, SA002: 0.6910
- PR028: mean top-5=0.7057; appearances=3; neighbors SA008: 0.7318, SA007: 0.7099, PR025: 0.6979, PR033: 0.6975, PR004: 0.6915
- PR032: mean top-5=0.6415; appearances=1; neighbors PR003: 0.6758, PR022: 0.6391, SA004: 0.6389, SA003: 0.6309, SA031: 0.6227
- PR034: mean top-5=0.6953; appearances=2; neighbors PR011: 0.7266, LF009: 0.7141, PR012: 0.6876, PR014: 0.6855, SA032: 0.6625
- RX001: mean top-5=0.6904; appearances=5; neighbors LF008: 0.7195, SA009: 0.7166, SA001: 0.6770, SA008: 0.6697, LF006: 0.6693
- RX002: mean top-5=0.5985; appearances=0; neighbors PR030: 0.6048, LF014: 0.6043, SA002: 0.6021, PR027: 0.5913, PR025: 0.5900
- RX003: mean top-5=0.6366; appearances=1; neighbors LF010: 0.7318, SA031: 0.6211, LF013: 0.6118, PR032: 0.6106, RX001: 0.6078
- SA001: mean top-5=0.7935; appearances=8; neighbors PR016: 0.8079, PR001: 0.7999, PR019: 0.7908, SA010: 0.7857, SA014: 0.7830
- SA002: mean top-5=0.7258; appearances=7; neighbors PR016: 0.7890, PR025: 0.7382, PR019: 0.7348, PR027: 0.6910, SA008: 0.6761
- SA003: mean top-5=0.7946; appearances=17; neighbors PR022: 0.8587, PR012: 0.7968, PR003: 0.7807, SA004: 0.7728, SA017: 0.7639
- SA004: mean top-5=0.8034; appearances=9; neighbors PR003: 0.9018, PR001: 0.8001, SA014: 0.7880, SA003: 0.7728, PR005: 0.7545
- SA006: mean top-5=0.7127; appearances=8; neighbors OP004: 0.7503, SA005: 0.7233, SA033: 0.7146, LF006: 0.6955, OP003: 0.6796
- SA007: mean top-5=0.7201; appearances=5; neighbors SA003: 0.7433, PR012: 0.7209, SA009: 0.7181, PR028: 0.7099, SA001: 0.7085
- SA009: mean top-5=0.7036; appearances=3; neighbors SA003: 0.7184, SA007: 0.7181, RX001: 0.7166, PR003: 0.6854, SA004: 0.6797
- SA010: mean top-5=0.7743; appearances=7; neighbors SA001: 0.7857, PR021: 0.7838, PR020: 0.7765, PR022: 0.7656, PR001: 0.7597
- SA011: mean top-5=0.7455; appearances=3; neighbors PR012: 0.8416, PR017: 0.7631, SA032: 0.7277, SA019: 0.7000, SA007: 0.6948
- SA014: mean top-5=0.7824; appearances=8; neighbors PR003: 0.8000, SA004: 0.7880, SA001: 0.7830, PR001: 0.7712, PR019: 0.7696
- SA016: mean top-5=0.6523; appearances=3; neighbors LF023: 0.7312, LF022: 0.7152, LF018: 0.6288, LF024: 0.6056, SA015: 0.5806
- SA018: mean top-5=0.7435; appearances=6; neighbors OP009: 0.8054, SA035: 0.7548, PR020: 0.7303, SA015: 0.7198, SA019: 0.7071
- SA019: mean top-5=0.7669; appearances=9; neighbors PR001: 0.7855, PR012: 0.7774, PR017: 0.7653, PR003: 0.7608, SA035: 0.7456
- SA020: mean top-5=0.6878; appearances=4; neighbors LF006: 0.7113, OP004: 0.7103, SA010: 0.6745, SA006: 0.6727, SA005: 0.6704
- SA022: mean top-5=0.6818; appearances=2; neighbors SA024: 0.7288, LF025: 0.7142, OP003: 0.6675, OP004: 0.6531, SA020: 0.6454
- SA023: mean top-5=0.6627; appearances=1; neighbors SA024: 0.7059, SA035: 0.6880, OP004: 0.6525, PR029: 0.6345, SA015: 0.6328
- SA024: mean top-5=0.6933; appearances=4; neighbors SA022: 0.7288, SA023: 0.7059, LF026: 0.6885, OP003: 0.6733, SA035: 0.6702
- SA025: mean top-5=0.6868; appearances=3; neighbors OP016: 0.7801, OP005: 0.7229, LF026: 0.6640, OP006: 0.6519, OP015: 0.6150
- SA026: mean top-5=0.6390; appearances=1; neighbors SA027: 0.6591, OP004: 0.6549, OP005: 0.6416, SA036: 0.6336, LF026: 0.6061
- SA027: mean top-5=0.6777; appearances=6; neighbors OP005: 0.7150, OP018: 0.6853, OP002: 0.6823, SA026: 0.6591, SA036: 0.6471
- SA028: mean top-5=0.6800; appearances=2; neighbors SA035: 0.6910, SA015: 0.6860, LF026: 0.6831, PR012: 0.6726, SA018: 0.6675
- SA029: mean top-5=0.6506; appearances=1; neighbors OP011: 0.7190, SA024: 0.6688, OP003: 0.6522, LF026: 0.6206, OP008: 0.5923
- SA031: mean top-5=0.6941; appearances=4; neighbors OP015: 0.7137, OP004: 0.6981, LF008: 0.6921, SA003: 0.6874, PR003: 0.6794
- SA032: mean top-5=0.7646; appearances=6; neighbors PR012: 0.8382, PR022: 0.7746, SA003: 0.7516, PR013: 0.7309, SA011: 0.7277
- SA033: mean top-5=0.7130; appearances=4; neighbors SA005: 0.7464, SA006: 0.7146, LF014: 0.7067, SA012: 0.7000, OP015: 0.6973
- SA034: mean top-5=0.6676; appearances=2; neighbors SA036: 0.6956, LF025: 0.6889, SA015: 0.6737, SA012: 0.6470, LF022: 0.6325
- SA036: mean top-5=0.6770; appearances=8; neighbors OP005: 0.7012, SA034: 0.6956, OP004: 0.6742, SA028: 0.6668, SA027: 0.6471

## text-embedding-3-large / B

108 chunks; 3072 dimensions. Near-duplicate pairs (cosine ≥ .95): 0. Exact text duplicate groups: 0.

Candidates require human review. Different topic labels do not establish a defect. Broad chunks: top 5% neighbor frequency and at least 3 neighbor topics. Cross-topic: at least 3 neighbor topics and 2 neighbors with a different ID prefix. No source content or vectors were removed or changed.

### Outliers

- LF012: mean top-5=0.4700; appearances=0; neighbors RX001: 0.4898, LF011: 0.4858, LF001: 0.4613, PR031: 0.4586, LF008: 0.4546
- OP002: mean top-5=0.4944; appearances=1; neighbors OP018: 0.5256, SA027: 0.5136, OP001: 0.5125, OP009: 0.4736, SA026: 0.4469
- OP006: mean top-5=0.5019; appearances=0; neighbors SA025: 0.5897, SA036: 0.4917, OP014: 0.4818, SA026: 0.4735, OP005: 0.4730
- OP011: mean top-5=0.4753; appearances=1; neighbors OP018: 0.5070, SA029: 0.4971, OP009: 0.4751, SA018: 0.4533, LF026: 0.4440
- OP016: mean top-5=0.5007; appearances=1; neighbors SA025: 0.5703, PR020: 0.5100, SA035: 0.4926, SA028: 0.4667, OP005: 0.4641
- OP018: mean top-5=0.5138; appearances=4; neighbors SA027: 0.5879, OP002: 0.5256, OP011: 0.5070, PR007: 0.4778, OP001: 0.4708

### Broad/common chunks

- PR016: mean top-5=0.6407; appearances=14; neighbors SA002: 0.7132, RX001: 0.6516, SA011: 0.6292, LF006: 0.6112, PR017: 0.5984
- PR022: mean top-5=0.6609; appearances=15; neighbors SA004: 0.7017, SA032: 0.6652, SA002: 0.6562, SA003: 0.6517, PR027: 0.6300
- RX001: mean top-5=0.6320; appearances=21; neighbors PR016: 0.6516, SA002: 0.6493, SA019: 0.6255, SA031: 0.6181, PR027: 0.6156
- SA002: mean top-5=0.6676; appearances=14; neighbors PR016: 0.7132, LF010: 0.6765, PR022: 0.6562, RX001: 0.6493, PR027: 0.6429
- SA024: mean top-5=0.6239; appearances=14; neighbors SA022: 0.6690, SA025: 0.6515, PR005: 0.6022, SA026: 0.6002, SA029: 0.5968
- SA025: mean top-5=0.6263; appearances=18; neighbors SA024: 0.6515, SA026: 0.6413, LF026: 0.6136, OP003: 0.6130, LF014: 0.6123
- SA033: mean top-5=0.6352; appearances=15; neighbors SA012: 0.7044, LF014: 0.6375, SA019: 0.6174, SA025: 0.6091, SA023: 0.6076

### Cross-topic neighborhoods

- LF001: mean top-5=0.6134; appearances=6; neighbors PR001: 0.6650, SA001: 0.6415, SA014: 0.5962, LF005: 0.5881, SA032: 0.5763
- LF002: mean top-5=0.5151; appearances=2; neighbors OP014: 0.5559, LF022: 0.5413, LF005: 0.5326, SA026: 0.4766, SA036: 0.4689
- LF003: mean top-5=0.5382; appearances=1; neighbors LF008: 0.5663, LF001: 0.5581, OP004: 0.5237, PR016: 0.5221, SA031: 0.5209
- LF004: mean top-5=0.5741; appearances=2; neighbors LF009: 0.5874, LF013: 0.5785, RX001: 0.5746, LF008: 0.5718, OP015: 0.5582
- LF006: mean top-5=0.6008; appearances=5; neighbors PR016: 0.6112, SA031: 0.6003, SA020: 0.5998, SA010: 0.5976, RX001: 0.5952
- LF007: mean top-5=0.5378; appearances=1; neighbors LF008: 0.5677, OP014: 0.5580, LF006: 0.5400, OP008: 0.5174, OP004: 0.5057
- LF008: mean top-5=0.6203; appearances=9; neighbors LF013: 0.7167, LF011: 0.6028, PR016: 0.5982, SA002: 0.5946, SA033: 0.5893
- LF009: mean top-5=0.5700; appearances=4; neighbors PR034: 0.5875, LF004: 0.5874, LF013: 0.5778, SA002: 0.5522, RX002: 0.5451
- LF010: mean top-5=0.6231; appearances=5; neighbors SA002: 0.6765, PR022: 0.6198, RX001: 0.6114, SA003: 0.6104, PR025: 0.5977
- LF011: mean top-5=0.5690; appearances=3; neighbors LF008: 0.6028, LF013: 0.5762, PR025: 0.5577, PR016: 0.5572, SA033: 0.5511
- LF012: mean top-5=0.4700; appearances=0; neighbors RX001: 0.4898, LF011: 0.4858, LF001: 0.4613, PR031: 0.4586, LF008: 0.4546
- LF013: mean top-5=0.6153; appearances=8; neighbors LF008: 0.7167, RX001: 0.6022, OP004: 0.5999, LF010: 0.5793, LF004: 0.5785
- LF014: mean top-5=0.6078; appearances=9; neighbors SA033: 0.6375, SA025: 0.6123, SA026: 0.6041, SA023: 0.5972, LF026: 0.5881
- LF017: mean top-5=0.6332; appearances=11; neighbors LF015: 0.7068, SA022: 0.6364, PR027: 0.6092, SA025: 0.6071, LF019: 0.6064
- LF018: mean top-5=0.5810; appearances=2; neighbors LF024: 0.6312, LF021: 0.6279, LF015: 0.5597, SA023: 0.5572, SA033: 0.5291
- LF022: mean top-5=0.5749; appearances=5; neighbors SA036: 0.6362, SA034: 0.5835, SA026: 0.5570, LF024: 0.5490, SA025: 0.5488
- LF023: mean top-5=0.5540; appearances=2; neighbors SA016: 0.5860, LF015: 0.5795, SA015: 0.5373, LF021: 0.5366, LF017: 0.5307
- LF025: mean top-5=0.5816; appearances=3; neighbors SA023: 0.6017, SA022: 0.5937, SA034: 0.5778, SA025: 0.5716, SA036: 0.5632
- LF026: mean top-5=0.5985; appearances=7; neighbors SA029: 0.6301, SA025: 0.6136, SA024: 0.5922, LF014: 0.5881, OP015: 0.5682
- OP001: mean top-5=0.5876; appearances=5; neighbors OP015: 0.6448, PR006: 0.6252, OP008: 0.5765, PR001: 0.5527, PR014: 0.5387
- OP002: mean top-5=0.4944; appearances=1; neighbors OP018: 0.5256, SA027: 0.5136, OP001: 0.5125, OP009: 0.4736, SA026: 0.4469
- OP003: mean top-5=0.6040; appearances=3; neighbors SA029: 0.6300, SA025: 0.6130, SA022: 0.6051, SA024: 0.5891, SA033: 0.5826
- OP004: mean top-5=0.5597; appearances=3; neighbors LF013: 0.5999, LF008: 0.5877, RX001: 0.5504, LF011: 0.5368, LF003: 0.5237
- OP005: mean top-5=0.5795; appearances=5; neighbors SA025: 0.5940, SA028: 0.5918, SA036: 0.5858, SA027: 0.5854, SA026: 0.5403
- OP006: mean top-5=0.5019; appearances=0; neighbors SA025: 0.5897, SA036: 0.4917, OP014: 0.4818, SA026: 0.4735, OP005: 0.4730
- OP008: mean top-5=0.6037; appearances=5; neighbors OP015: 0.6642, PR014: 0.6313, SA019: 0.5811, OP001: 0.5765, RX001: 0.5656
- OP009: mean top-5=0.6127; appearances=8; neighbors SA018: 0.7024, SA034: 0.6038, SA015: 0.5906, PR020: 0.5890, SA026: 0.5776
- OP011: mean top-5=0.4753; appearances=1; neighbors OP018: 0.5070, SA029: 0.4971, OP009: 0.4751, SA018: 0.4533, LF026: 0.4440
- OP014: mean top-5=0.5293; appearances=3; neighbors LF007: 0.5580, LF002: 0.5559, OP015: 0.5247, SA036: 0.5056, OP008: 0.5025
- OP015: mean top-5=0.6267; appearances=7; neighbors OP008: 0.6642, OP001: 0.6448, PR014: 0.6255, SA033: 0.6036, RX001: 0.5955
- OP016: mean top-5=0.5007; appearances=1; neighbors SA025: 0.5703, PR020: 0.5100, SA035: 0.4926, SA028: 0.4667, OP005: 0.4641
- OP018: mean top-5=0.5138; appearances=4; neighbors SA027: 0.5879, OP002: 0.5256, OP011: 0.5070, PR007: 0.4778, OP001: 0.4708
- PR001: mean top-5=0.6666; appearances=8; neighbors SA001: 0.7437, LF001: 0.6650, PR003: 0.6600, SA014: 0.6517, PR022: 0.6126
- PR002: mean top-5=0.5527; appearances=0; neighbors PR004: 0.5785, SA004: 0.5635, SA008: 0.5567, SA010: 0.5326, SA017: 0.5323
- PR003: mean top-5=0.6316; appearances=6; neighbors SA004: 0.7420, PR001: 0.6600, SA014: 0.5858, PR005: 0.5852, PR022: 0.5849
- PR004: mean top-5=0.6222; appearances=9; neighbors SA004: 0.6323, PR013: 0.6259, PR028: 0.6246, SA003: 0.6198, SA008: 0.6083
- PR005: mean top-5=0.5948; appearances=8; neighbors SA024: 0.6022, PR001: 0.5980, SA019: 0.5962, SA025: 0.5926, PR003: 0.5852
- PR006: mean top-5=0.5889; appearances=4; neighbors OP001: 0.6252, PR008: 0.6003, PR014: 0.5845, PR007: 0.5792, OP015: 0.5552
- PR009: mean top-5=0.5455; appearances=0; neighbors PR001: 0.5790, SA019: 0.5593, SA004: 0.5338, PR011: 0.5293, PR017: 0.5259
- PR010: mean top-5=0.5589; appearances=0; neighbors PR003: 0.5750, SA002: 0.5651, SA004: 0.5628, PR012: 0.5505, PR008: 0.5413
- PR011: mean top-5=0.5721; appearances=3; neighbors PR008: 0.5936, PR025: 0.5830, PR030: 0.5661, SA002: 0.5658, LF010: 0.5518
- PR012: mean top-5=0.6267; appearances=5; neighbors SA032: 0.6937, PR013: 0.6520, SA011: 0.6177, SA003: 0.5983, PR022: 0.5715
- PR013: mean top-5=0.6186; appearances=4; neighbors SA032: 0.6611, PR012: 0.6520, PR004: 0.6259, SA003: 0.5800, SA010: 0.5741
- PR014: mean top-5=0.6081; appearances=6; neighbors OP008: 0.6313, OP015: 0.6255, SA031: 0.6031, SA032: 0.5960, PR006: 0.5845
- PR015: mean top-5=0.5723; appearances=2; neighbors PR022: 0.6278, PR017: 0.5758, SA004: 0.5659, RX001: 0.5487, PR032: 0.5431
- PR016: mean top-5=0.6407; appearances=14; neighbors SA002: 0.7132, RX001: 0.6516, SA011: 0.6292, LF006: 0.6112, PR017: 0.5984
- PR017: mean top-5=0.6133; appearances=6; neighbors SA004: 0.6385, PR022: 0.6293, PR032: 0.6085, PR016: 0.5984, RX001: 0.5918
- PR018: mean top-5=0.5565; appearances=1; neighbors SA007: 0.6179, PR016: 0.5483, SA011: 0.5435, SA012: 0.5369, SA031: 0.5359
- PR019: mean top-5=0.5390; appearances=0; neighbors PR005: 0.5597, SA023: 0.5449, SA036: 0.5360, SA024: 0.5301, SA014: 0.5244
- PR020: mean top-5=0.5421; appearances=3; neighbors OP009: 0.5890, PR021: 0.5602, SA010: 0.5299, SA015: 0.5216, OP016: 0.5100
- PR022: mean top-5=0.6609; appearances=15; neighbors SA004: 0.7017, SA032: 0.6652, SA002: 0.6562, SA003: 0.6517, PR027: 0.6300
- PR025: mean top-5=0.6007; appearances=9; neighbors PR030: 0.6347, LF010: 0.5977, PR016: 0.5947, PR027: 0.5884, RX001: 0.5882
- PR026: mean top-5=0.5565; appearances=2; neighbors LF014: 0.5826, PR005: 0.5596, LF026: 0.5569, RX003: 0.5433, PR025: 0.5402
- PR027: mean top-5=0.6251; appearances=9; neighbors SA002: 0.6429, PR022: 0.6300, SA032: 0.6280, RX001: 0.6156, LF017: 0.6092
- PR028: mean top-5=0.5980; appearances=2; neighbors PR004: 0.6246, SA003: 0.6090, SA002: 0.5950, PR025: 0.5873, PR033: 0.5741
- PR029: mean top-5=0.5284; appearances=0; neighbors PR005: 0.5799, PR026: 0.5363, SA008: 0.5102, PR031: 0.5080, SA024: 0.5076
- PR030: mean top-5=0.5950; appearances=5; neighbors PR025: 0.6347, RX001: 0.5963, RX002: 0.5872, PR016: 0.5802, SA032: 0.5767
- PR031: mean top-5=0.5486; appearances=2; neighbors PR027: 0.5637, SA024: 0.5535, SA025: 0.5462, LF017: 0.5417, PR005: 0.5377
- PR034: mean top-5=0.5722; appearances=2; neighbors LF009: 0.5875, PR014: 0.5736, SA006: 0.5722, PR005: 0.5645, PR030: 0.5631
- RX001: mean top-5=0.6320; appearances=21; neighbors PR016: 0.6516, SA002: 0.6493, SA019: 0.6255, SA031: 0.6181, PR027: 0.6156
- RX002: mean top-5=0.5670; appearances=2; neighbors PR030: 0.5872, RX001: 0.5698, PR025: 0.5684, PR016: 0.5645, LF009: 0.5451
- RX003: mean top-5=0.5566; appearances=1; neighbors LF010: 0.5937, LF013: 0.5659, RX001: 0.5490, PR026: 0.5433, PR025: 0.5312
- SA001: mean top-5=0.6588; appearances=3; neighbors PR001: 0.7437, SA014: 0.7261, LF001: 0.6415, SA019: 0.5996, SA033: 0.5829
- SA002: mean top-5=0.6676; appearances=14; neighbors PR016: 0.7132, LF010: 0.6765, PR022: 0.6562, RX001: 0.6493, PR027: 0.6429
- SA003: mean top-5=0.6256; appearances=13; neighbors PR022: 0.6517, SA004: 0.6271, PR004: 0.6198, SA010: 0.6152, SA008: 0.6143
- SA004: mean top-5=0.6683; appearances=11; neighbors PR003: 0.7420, PR022: 0.7017, PR017: 0.6385, PR004: 0.6323, SA003: 0.6271
- SA005: mean top-5=0.5865; appearances=2; neighbors SA033: 0.5944, SA008: 0.5875, PR004: 0.5855, RX001: 0.5830, SA011: 0.5820
- SA006: mean top-5=0.5383; appearances=1; neighbors PR034: 0.5722, RX001: 0.5547, LF009: 0.5418, LF006: 0.5208, SA010: 0.5020
- SA007: mean top-5=0.6241; appearances=4; neighbors SA011: 0.6495, SA008: 0.6460, PR018: 0.6179, SA003: 0.6097, PR004: 0.5972
- SA009: mean top-5=0.5658; appearances=0; neighbors SA003: 0.5797, PR013: 0.5679, SA004: 0.5666, LF008: 0.5621, SA007: 0.5527
- SA010: mean top-5=0.6117; appearances=7; neighbors SA002: 0.6233, SA003: 0.6152, PR022: 0.6100, PR027: 0.6067, SA020: 0.6035
- SA011: mean top-5=0.6134; appearances=5; neighbors SA007: 0.6495, PR016: 0.6292, PR012: 0.6177, SA003: 0.5885, SA005: 0.5820
- SA014: mean top-5=0.6269; appearances=5; neighbors SA001: 0.7261, PR001: 0.6517, LF001: 0.5962, PR003: 0.5858, SA024: 0.5746
- SA016: mean top-5=0.5586; appearances=1; neighbors LF023: 0.5860, SA023: 0.5815, SA025: 0.5440, LF022: 0.5421, LF015: 0.5392
- SA020: mean top-5=0.6011; appearances=4; neighbors SA022: 0.6337, SA010: 0.6035, LF006: 0.5998, SA033: 0.5859, LF017: 0.5827
- SA022: mean top-5=0.6276; appearances=5; neighbors SA024: 0.6690, LF017: 0.6364, SA020: 0.6337, OP003: 0.6051, LF025: 0.5937
- SA023: mean top-5=0.5993; appearances=12; neighbors SA033: 0.6076, LF025: 0.6017, LF014: 0.5972, SA015: 0.5958, SA024: 0.5941
- SA025: mean top-5=0.6263; appearances=18; neighbors SA024: 0.6515, SA026: 0.6413, LF026: 0.6136, OP003: 0.6130, LF014: 0.6123
- SA026: mean top-5=0.6007; appearances=11; neighbors SA025: 0.6413, LF014: 0.6041, SA024: 0.6002, SA027: 0.5804, OP009: 0.5776
- SA027: mean top-5=0.5638; appearances=4; neighbors OP018: 0.5879, OP005: 0.5854, SA026: 0.5804, OP009: 0.5376, SA036: 0.5276
- SA028: mean top-5=0.5604; appearances=2; neighbors OP005: 0.5918, SA025: 0.5749, SA036: 0.5677, LF026: 0.5369, SA024: 0.5307
- SA029: mean top-5=0.5901; appearances=4; neighbors LF026: 0.6301, OP003: 0.6300, SA024: 0.5968, SA025: 0.5692, SA033: 0.5244
- SA031: mean top-5=0.6050; appearances=7; neighbors RX001: 0.6181, SA019: 0.6107, PR014: 0.6031, LF006: 0.6003, PR004: 0.5925
- SA032: mean top-5=0.6512; appearances=9; neighbors PR012: 0.6937, PR022: 0.6652, PR013: 0.6611, PR027: 0.6280, SA004: 0.6079
- SA034: mean top-5=0.6024; appearances=5; neighbors SA036: 0.6483, OP009: 0.6038, SA015: 0.5987, LF022: 0.5835, LF025: 0.5778
- SA036: mean top-5=0.6106; appearances=13; neighbors SA034: 0.6483, LF022: 0.6362, SA015: 0.5949, LF014: 0.5880, OP005: 0.5858

## text-embedding-3-large / C

108 chunks; 3072 dimensions. Near-duplicate pairs (cosine ≥ .95): 0. Exact text duplicate groups: 0.

Candidates require human review. Different topic labels do not establish a defect. Broad chunks: top 5% neighbor frequency and at least 3 neighbor topics. Cross-topic: at least 3 neighbor topics and 2 neighbors with a different ID prefix. No source content or vectors were removed or changed.

### Outliers

- LF024: mean top-5=0.5768; appearances=2; neighbors LF008: 0.6305, LF018: 0.5922, LF022: 0.5755, SA016: 0.5467, LF023: 0.5391
- OP002: mean top-5=0.5607; appearances=1; neighbors OP018: 0.6524, SA027: 0.5562, OP001: 0.5373, OP003: 0.5292, OP005: 0.5286
- OP006: mean top-5=0.5678; appearances=2; neighbors SA025: 0.6418, OP005: 0.5954, OP016: 0.5662, LF024: 0.5244, SA026: 0.5111
- OP011: mean top-5=0.5860; appearances=2; neighbors SA029: 0.6161, OP009: 0.5900, LF026: 0.5859, OP018: 0.5726, OP008: 0.5654
- OP016: mean top-5=0.5796; appearances=3; neighbors SA025: 0.7045, OP005: 0.6152, OP006: 0.5662, LF026: 0.5132, SA035: 0.4990
- RX002: mean top-5=0.5543; appearances=0; neighbors PR016: 0.5774, LF009: 0.5671, SA002: 0.5466, PR030: 0.5434, PR025: 0.5368

### Broad/common chunks

- LF008: mean top-5=0.6975; appearances=17; neighbors LF013: 0.7089, OP015: 0.7031, LF006: 0.7007, LF007: 0.6885, RX001: 0.6862
- PR001: mean top-5=0.7894; appearances=19; neighbors PR003: 0.8420, PR017: 0.7948, SA001: 0.7744, PR005: 0.7708, PR020: 0.7652
- PR003: mean top-5=0.8033; appearances=17; neighbors SA004: 0.8660, PR001: 0.8420, PR005: 0.7784, PR017: 0.7662, SA014: 0.7642
- PR017: mean top-5=0.7729; appearances=14; neighbors PR001: 0.7948, PR012: 0.7756, SA019: 0.7690, PR003: 0.7662, PR022: 0.7591
- SA001: mean top-5=0.7604; appearances=14; neighbors SA010: 0.7792, PR001: 0.7744, PR019: 0.7729, SA014: 0.7468, PR016: 0.7286
- SA003: mean top-5=0.7557; appearances=15; neighbors PR022: 0.7919, SA004: 0.7616, SA017: 0.7514, PR012: 0.7381, PR003: 0.7356

### Cross-topic neighborhoods

- LF006: mean top-5=0.6912; appearances=9; neighbors OP003: 0.7142, LF008: 0.7007, LF014: 0.6824, OP015: 0.6801, LF017: 0.6788
- LF007: mean top-5=0.6393; appearances=2; neighbors LF008: 0.6885, LF006: 0.6650, OP014: 0.6577, SA006: 0.5979, SA031: 0.5874
- LF008: mean top-5=0.6975; appearances=17; neighbors LF013: 0.7089, OP015: 0.7031, LF006: 0.7007, LF007: 0.6885, RX001: 0.6862
- LF009: mean top-5=0.6806; appearances=6; neighbors PR034: 0.7277, LF004: 0.7175, SA002: 0.6673, SA006: 0.6555, PR030: 0.6348
- LF010: mean top-5=0.7017; appearances=4; neighbors LF013: 0.7245, RX003: 0.7177, LF011: 0.7083, LF008: 0.6795, PR025: 0.6787
- LF012: mean top-5=0.5908; appearances=2; neighbors LF011: 0.6710, LF001: 0.6377, LF008: 0.5608, SA014: 0.5498, OP001: 0.5346
- LF014: mean top-5=0.6696; appearances=3; neighbors PR026: 0.6953, LF006: 0.6824, PR027: 0.6667, SA033: 0.6546, LF013: 0.6490
- LF023: mean top-5=0.6189; appearances=3; neighbors SA016: 0.6740, LF022: 0.6333, SA015: 0.6233, LF025: 0.5914, LF017: 0.5723
- LF025: mean top-5=0.6166; appearances=3; neighbors LF017: 0.6279, SA022: 0.6197, SA034: 0.6134, LF022: 0.6129, SA015: 0.6090
- LF026: mean top-5=0.6526; appearances=13; neighbors SA024: 0.6732, SA029: 0.6504, LF005: 0.6495, OP005: 0.6476, OP003: 0.6421
- OP001: mean top-5=0.6983; appearances=6; neighbors OP015: 0.7395, PR006: 0.7046, PR001: 0.6990, PR003: 0.6873, SA001: 0.6611
- OP003: mean top-5=0.6619; appearances=6; neighbors LF006: 0.7142, OP015: 0.6749, LF026: 0.6421, SA018: 0.6407, OP009: 0.6376
- OP004: mean top-5=0.6450; appearances=2; neighbors LF008: 0.6647, SA006: 0.6495, OP015: 0.6443, LF006: 0.6376, OP014: 0.6291
- OP005: mean top-5=0.6286; appearances=9; neighbors SA027: 0.6604, LF026: 0.6476, SA025: 0.6221, OP016: 0.6152, SA036: 0.5979
- OP006: mean top-5=0.5678; appearances=2; neighbors SA025: 0.6418, OP005: 0.5954, OP016: 0.5662, LF024: 0.5244, SA026: 0.5111
- OP009: mean top-5=0.6524; appearances=4; neighbors SA018: 0.7265, SA019: 0.6477, OP003: 0.6376, SA035: 0.6339, SA020: 0.6165
- OP011: mean top-5=0.5860; appearances=2; neighbors SA029: 0.6161, OP009: 0.5900, LF026: 0.5859, OP018: 0.5726, OP008: 0.5654
- OP014: mean top-5=0.6625; appearances=4; neighbors OP015: 0.6719, SA031: 0.6666, OP008: 0.6640, LF007: 0.6577, LF008: 0.6523
- OP015: mean top-5=0.7084; appearances=13; neighbors OP001: 0.7395, SA001: 0.7049, LF008: 0.7031, SA019: 0.6976, SA031: 0.6969
- OP016: mean top-5=0.5796; appearances=3; neighbors SA025: 0.7045, OP005: 0.6152, OP006: 0.5662, LF026: 0.5132, SA035: 0.4990
- OP018: mean top-5=0.5872; appearances=3; neighbors OP002: 0.6524, SA027: 0.6095, OP011: 0.5726, PR007: 0.5518, OP005: 0.5498
- PR002: mean top-5=0.6738; appearances=0; neighbors SA004: 0.7078, PR001: 0.6709, PR004: 0.6644, SA007: 0.6642, PR003: 0.6616
- PR003: mean top-5=0.8033; appearances=17; neighbors SA004: 0.8660, PR001: 0.8420, PR005: 0.7784, PR017: 0.7662, SA014: 0.7642
- PR004: mean top-5=0.6823; appearances=3; neighbors SA033: 0.6987, PR003: 0.6861, SA003: 0.6834, SA004: 0.6721, SA007: 0.6712
- PR012: mean top-5=0.7726; appearances=12; neighbors SA032: 0.8244, SA011: 0.7790, PR017: 0.7756, PR022: 0.7459, SA003: 0.7381
- PR013: mean top-5=0.6933; appearances=4; neighbors PR014: 0.7321, PR012: 0.7119, SA032: 0.6767, SA003: 0.6755, PR011: 0.6702
- PR016: mean top-5=0.7320; appearances=4; neighbors PR019: 0.8037, SA002: 0.7773, SA001: 0.7286, PR017: 0.6777, SA014: 0.6725
- PR019: mean top-5=0.7430; appearances=5; neighbors PR016: 0.8037, SA001: 0.7729, SA014: 0.7460, SA019: 0.6989, SA002: 0.6936
- PR020: mean top-5=0.7439; appearances=5; neighbors PR021: 0.7781, SA035: 0.7685, PR001: 0.7652, SA010: 0.7185, SA018: 0.6892
- PR021: mean top-5=0.7259; appearances=2; neighbors PR020: 0.7781, PR001: 0.7603, SA003: 0.7055, SA035: 0.6935, SA010: 0.6924
- PR027: mean top-5=0.6872; appearances=8; neighbors PR025: 0.7041, SA033: 0.6973, OP015: 0.6889, PR026: 0.6772, SA010: 0.6684
- PR028: mean top-5=0.6678; appearances=3; neighbors SA008: 0.6802, PR004: 0.6687, PR033: 0.6670, SA007: 0.6636, PR029: 0.6593
- RX001: mean top-5=0.6628; appearances=3; neighbors LF008: 0.6862, OP015: 0.6741, LF006: 0.6597, SA008: 0.6477, SA009: 0.6464
- RX002: mean top-5=0.5543; appearances=0; neighbors PR016: 0.5774, LF009: 0.5671, SA002: 0.5466, PR030: 0.5434, PR025: 0.5368
- RX003: mean top-5=0.6128; appearances=1; neighbors LF010: 0.7177, LF009: 0.5930, LF013: 0.5892, RX001: 0.5825, PR032: 0.5818
- SA001: mean top-5=0.7604; appearances=14; neighbors SA010: 0.7792, PR001: 0.7744, PR019: 0.7729, SA014: 0.7468, PR016: 0.7286
- SA002: mean top-5=0.7064; appearances=5; neighbors PR016: 0.7773, SA001: 0.7036, PR019: 0.6936, PR025: 0.6869, SA008: 0.6705
- SA003: mean top-5=0.7557; appearances=15; neighbors PR022: 0.7919, SA004: 0.7616, SA017: 0.7514, PR012: 0.7381, PR003: 0.7356
- SA004: mean top-5=0.7698; appearances=7; neighbors PR003: 0.8660, PR001: 0.7638, SA003: 0.7616, SA014: 0.7395, PR005: 0.7180
- SA006: mean top-5=0.6642; appearances=6; neighbors SA033: 0.7173, LF009: 0.6555, SA001: 0.6526, OP004: 0.6495, LF006: 0.6462
- SA008: mean top-5=0.6943; appearances=8; neighbors SA007: 0.7204, SA033: 0.7039, SA012: 0.6929, PR028: 0.6802, LF008: 0.6739
- SA009: mean top-5=0.6696; appearances=2; neighbors SA007: 0.7050, SA003: 0.6797, SA008: 0.6673, LF008: 0.6497, RX001: 0.6464
- SA010: mean top-5=0.7296; appearances=5; neighbors SA001: 0.7792, PR022: 0.7197, PR020: 0.7185, PR001: 0.7172, SA035: 0.7131
- SA011: mean top-5=0.7019; appearances=4; neighbors PR012: 0.7790, SA032: 0.6998, SA007: 0.6803, SA003: 0.6783, PR017: 0.6720
- SA014: mean top-5=0.7484; appearances=9; neighbors PR003: 0.7642, SA001: 0.7468, PR019: 0.7460, PR001: 0.7457, SA004: 0.7395
- SA016: mean top-5=0.6043; appearances=2; neighbors LF023: 0.6740, SA015: 0.6178, LF022: 0.6014, SA034: 0.5651, LF018: 0.5633
- SA018: mean top-5=0.7087; appearances=6; neighbors OP009: 0.7265, SA035: 0.7178, SA019: 0.7112, SA015: 0.6989, PR020: 0.6892
- SA019: mean top-5=0.7418; appearances=11; neighbors PR017: 0.7690, PR001: 0.7498, SA015: 0.7355, SA014: 0.7339, SA001: 0.7207
- SA020: mean top-5=0.6606; appearances=3; neighbors SA022: 0.6831, SA010: 0.6696, LF006: 0.6635, OP015: 0.6444, SA005: 0.6424
- SA025: mean top-5=0.6314; appearances=4; neighbors OP016: 0.7045, OP006: 0.6418, OP005: 0.6221, LF026: 0.6033, SA027: 0.5851
- SA026: mean top-5=0.5938; appearances=2; neighbors SA027: 0.6849, SA036: 0.5883, LF026: 0.5737, OP005: 0.5631, SA006: 0.5589
- SA027: mean top-5=0.6360; appearances=6; neighbors SA026: 0.6849, OP005: 0.6604, SA036: 0.6403, OP018: 0.6095, SA025: 0.5851
- SA029: mean top-5=0.6188; appearances=2; neighbors LF026: 0.6504, OP003: 0.6189, OP011: 0.6161, SA024: 0.6108, SA015: 0.5976
- SA031: mean top-5=0.6705; appearances=3; neighbors OP015: 0.6969, SA003: 0.6719, OP014: 0.6666, LF008: 0.6607, SA001: 0.6566
- SA032: mean top-5=0.7239; appearances=4; neighbors PR012: 0.8244, SA003: 0.7213, SA011: 0.6998, PR022: 0.6971, PR013: 0.6767
- SA033: mean top-5=0.7041; appearances=7; neighbors SA006: 0.7173, SA008: 0.7039, SA005: 0.7033, PR004: 0.6987, PR027: 0.6973
- SA036: mean top-5=0.6307; appearances=4; neighbors SA034: 0.7005, SA027: 0.6403, LF026: 0.6170, OP004: 0.5980, OP005: 0.5979

## text-embedding-3-small / A

108 chunks; 1536 dimensions. Near-duplicate pairs (cosine ≥ .95): 0. Exact text duplicate groups: 0.

Candidates require human review. Different topic labels do not establish a defect. Broad chunks: top 5% neighbor frequency and at least 3 neighbor topics. Cross-topic: at least 3 neighbor topics and 2 neighbors with a different ID prefix. No source content or vectors were removed or changed.

### Outliers

- LF002: mean top-5=0.6031; appearances=1; neighbors LF003: 0.7088, LF001: 0.5913, SA006: 0.5838, LF008: 0.5681, LF005: 0.5637
- LF022: mean top-5=0.6073; appearances=2; neighbors LF005: 0.6635, LF023: 0.6090, OP004: 0.5955, OP003: 0.5918, LF008: 0.5768
- LF024: mean top-5=0.5737; appearances=1; neighbors SA016: 0.6355, LF026: 0.5719, LF008: 0.5562, SA036: 0.5534, OP003: 0.5516
- LF025: mean top-5=0.5938; appearances=2; neighbors SA034: 0.6522, LF023: 0.5899, SA023: 0.5825, SA024: 0.5736, SA022: 0.5705
- OP006: mean top-5=0.5668; appearances=1; neighbors OP005: 0.5835, SA025: 0.5753, SA016: 0.5616, OP016: 0.5599, SA036: 0.5534
- OP016: mean top-5=0.5721; appearances=2; neighbors SA025: 0.7432, OP006: 0.5599, OP005: 0.5551, LF026: 0.5052, SA028: 0.4969

### Broad/common chunks

- OP003: mean top-5=0.7004; appearances=13; neighbors OP004: 0.7159, SA024: 0.7123, LF026: 0.7121, OP015: 0.6834, SA020: 0.6784
- PR010: mean top-5=0.7461; appearances=13; neighbors PR009: 0.7753, PR012: 0.7644, SA003: 0.7440, PR001: 0.7416, PR015: 0.7053
- PR012: mean top-5=0.7815; appearances=18; neighbors SA032: 0.8081, SA003: 0.7968, PR015: 0.7832, PR010: 0.7644, PR022: 0.7550
- SA001: mean top-5=0.7840; appearances=16; neighbors PR019: 0.8116, SA014: 0.8087, PR016: 0.7719, SA019: 0.7710, PR001: 0.7568
- SA003: mean top-5=0.7766; appearances=15; neighbors PR022: 0.8001, SA032: 0.7980, PR012: 0.7968, PR010: 0.7440, SA009: 0.7440
- SA006: mean top-5=0.7328; appearances=15; neighbors SA033: 0.7627, SA005: 0.7399, SA008: 0.7274, LF006: 0.7198, LF009: 0.7143
- SA015: mean top-5=0.7501; appearances=13; neighbors SA012: 0.8020, SA017: 0.7715, PR018: 0.7367, SA001: 0.7234, SA023: 0.7168
- SA036: mean top-5=0.7120; appearances=14; neighbors OP005: 0.7444, OP004: 0.7200, OP018: 0.7177, OP011: 0.7009, SA027: 0.6769

### Cross-topic neighborhoods

- LF001: mean top-5=0.6609; appearances=4; neighbors LF012: 0.7121, SA014: 0.6689, LF005: 0.6488, SA001: 0.6392, LF003: 0.6358
- LF005: mean top-5=0.6399; appearances=4; neighbors LF022: 0.6635, LF001: 0.6488, SA015: 0.6405, SA001: 0.6279, SA014: 0.6189
- LF006: mean top-5=0.7032; appearances=7; neighbors LF008: 0.7336, SA006: 0.7198, SA033: 0.7084, OP003: 0.6771, LF017: 0.6768
- LF007: mean top-5=0.6723; appearances=3; neighbors OP014: 0.6964, LF008: 0.6731, LF006: 0.6721, SA006: 0.6702, SA008: 0.6496
- LF009: mean top-5=0.7091; appearances=7; neighbors LF004: 0.7362, PR034: 0.7245, SA006: 0.7143, LF013: 0.6887, PR011: 0.6815
- LF010: mean top-5=0.7438; appearances=6; neighbors LF011: 0.7804, RX003: 0.7747, RX002: 0.7377, LF013: 0.7327, LF008: 0.6936
- LF012: mean top-5=0.6429; appearances=2; neighbors LF001: 0.7121, LF011: 0.6863, SA014: 0.6304, LF004: 0.6072, PR003: 0.5787
- LF013: mean top-5=0.7077; appearances=7; neighbors LF010: 0.7327, LF014: 0.7084, RX002: 0.7014, SA006: 0.6994, LF011: 0.6966
- LF014: mean top-5=0.7021; appearances=9; neighbors SA033: 0.7145, LF013: 0.7084, RX002: 0.6999, LF011: 0.6966, SA006: 0.6913
- LF019: mean top-5=0.6551; appearances=2; neighbors LF020: 0.7531, LF021: 0.7466, LF017: 0.6022, SA015: 0.5907, SA024: 0.5827
- LF020: mean top-5=0.6613; appearances=3; neighbors LF019: 0.7531, LF021: 0.6937, LF017: 0.6539, SA020: 0.6043, SA015: 0.6013
- LF022: mean top-5=0.6073; appearances=2; neighbors LF005: 0.6635, LF023: 0.6090, OP004: 0.5955, OP003: 0.5918, LF008: 0.5768
- LF023: mean top-5=0.6171; appearances=3; neighbors SA016: 0.6942, LF022: 0.6090, SA015: 0.5999, SA036: 0.5925, LF025: 0.5899
- LF024: mean top-5=0.5737; appearances=1; neighbors SA016: 0.6355, LF026: 0.5719, LF008: 0.5562, SA036: 0.5534, OP003: 0.5516
- LF025: mean top-5=0.5938; appearances=2; neighbors SA034: 0.6522, LF023: 0.5899, SA023: 0.5825, SA024: 0.5736, SA022: 0.5705
- LF026: mean top-5=0.6933; appearances=9; neighbors OP003: 0.7121, OP005: 0.7107, SA024: 0.7065, OP004: 0.6694, SA036: 0.6676
- OP001: mean top-5=0.6788; appearances=3; neighbors PR006: 0.7386, OP015: 0.6859, PR001: 0.6597, PR010: 0.6554, PR014: 0.6544
- OP002: mean top-5=0.6680; appearances=3; neighbors OP018: 0.6949, SA027: 0.6916, OP004: 0.6690, OP011: 0.6439, SA036: 0.6404
- OP003: mean top-5=0.7004; appearances=13; neighbors OP004: 0.7159, SA024: 0.7123, LF026: 0.7121, OP015: 0.6834, SA020: 0.6784
- OP004: mean top-5=0.6923; appearances=9; neighbors SA036: 0.7200, OP003: 0.7159, SA006: 0.6826, SA033: 0.6733, LF026: 0.6694
- OP005: mean top-5=0.7226; appearances=8; neighbors SA027: 0.7980, SA036: 0.7444, LF026: 0.7107, OP011: 0.6923, OP018: 0.6675
- OP006: mean top-5=0.5668; appearances=1; neighbors OP005: 0.5835, SA025: 0.5753, SA016: 0.5616, OP016: 0.5599, SA036: 0.5534
- OP009: mean top-5=0.6740; appearances=2; neighbors SA018: 0.7776, OP011: 0.6750, OP018: 0.6557, SA036: 0.6496, OP002: 0.6120
- OP011: mean top-5=0.6847; appearances=6; neighbors OP018: 0.7077, SA036: 0.7009, OP005: 0.6923, OP009: 0.6750, SA027: 0.6475
- OP014: mean top-5=0.6568; appearances=3; neighbors LF007: 0.6964, PR014: 0.6575, OP015: 0.6526, OP008: 0.6499, OP004: 0.6278
- OP015: mean top-5=0.6990; appearances=5; neighbors OP008: 0.7406, PR014: 0.7109, OP001: 0.6859, OP003: 0.6834, LF006: 0.6743
- OP016: mean top-5=0.5721; appearances=2; neighbors SA025: 0.7432, OP006: 0.5599, OP005: 0.5551, LF026: 0.5052, SA028: 0.4969
- OP018: mean top-5=0.7073; appearances=6; neighbors SA027: 0.7486, SA036: 0.7177, OP011: 0.7077, OP002: 0.6949, OP005: 0.6675
- PR001: mean top-5=0.7676; appearances=11; neighbors PR003: 0.8140, SA004: 0.7637, PR020: 0.7621, SA001: 0.7568, PR010: 0.7416
- PR002: mean top-5=0.6936; appearances=1; neighbors SA007: 0.7321, PR004: 0.7013, SA003: 0.6900, SA009: 0.6766, PR005: 0.6683
- PR003: mean top-5=0.7731; appearances=8; neighbors SA004: 0.8436, PR001: 0.8140, SA014: 0.7540, SA001: 0.7338, SA019: 0.7203
- PR004: mean top-5=0.7223; appearances=3; neighbors SA003: 0.7406, PR012: 0.7291, PR028: 0.7202, SA033: 0.7185, SA032: 0.7030
- PR012: mean top-5=0.7815; appearances=18; neighbors SA032: 0.8081, SA003: 0.7968, PR015: 0.7832, PR010: 0.7644, PR022: 0.7550
- PR014: mean top-5=0.6908; appearances=6; neighbors OP008: 0.7159, OP015: 0.7109, PR013: 0.6981, PR010: 0.6715, OP014: 0.6575
- PR015: mean top-5=0.7201; appearances=7; neighbors PR012: 0.7832, SA003: 0.7209, PR010: 0.7053, SA009: 0.7003, PR017: 0.6907
- PR016: mean top-5=0.7531; appearances=4; neighbors PR019: 0.7982, SA002: 0.7966, SA001: 0.7719, SA014: 0.7176, SA019: 0.6813
- PR018: mean top-5=0.7185; appearances=5; neighbors SA015: 0.7367, SA017: 0.7272, SA012: 0.7271, SA033: 0.7023, PR010: 0.6990
- PR019: mean top-5=0.7609; appearances=5; neighbors SA001: 0.8116, PR016: 0.7982, SA014: 0.7680, PR031: 0.7221, PR010: 0.7047
- PR020: mean top-5=0.6891; appearances=2; neighbors PR001: 0.7621, SA035: 0.6942, SA010: 0.6888, SA001: 0.6534, SA019: 0.6469
- PR021: mean top-5=0.7050; appearances=5; neighbors SA003: 0.7235, SA032: 0.7103, PR005: 0.7025, PR008: 0.7000, PR012: 0.6888
- PR022: mean top-5=0.7522; appearances=6; neighbors SA003: 0.8001, SA032: 0.7915, PR012: 0.7550, SA010: 0.7093, PR001: 0.7053
- PR026: mean top-5=0.6755; appearances=3; neighbors PR030: 0.7239, PR029: 0.6767, PR025: 0.6682, LF014: 0.6647, RX002: 0.6443
- PR027: mean top-5=0.6699; appearances=2; neighbors SA010: 0.6837, PR029: 0.6796, PR031: 0.6773, PR016: 0.6547, LF014: 0.6542
- PR028: mean top-5=0.7201; appearances=6; neighbors SA008: 0.7352, SA007: 0.7319, PR004: 0.7202, PR029: 0.7188, PR033: 0.6943
- PR030: mean top-5=0.7023; appearances=4; neighbors PR026: 0.7239, PR025: 0.7151, SA002: 0.6973, LF010: 0.6878, LF014: 0.6873
- PR033: mean top-5=0.6821; appearances=1; neighbors PR012: 0.7197, PR028: 0.6943, SA032: 0.6808, PR019: 0.6607, SA010: 0.6553
- PR034: mean top-5=0.7057; appearances=2; neighbors PR011: 0.7356, LF009: 0.7245, SA006: 0.6986, SA032: 0.6933, PR012: 0.6763
- RX001: mean top-5=0.6670; appearances=0; neighbors SA009: 0.6968, SA008: 0.6701, SA001: 0.6574, SA033: 0.6563, LF008: 0.6547
- RX002: mean top-5=0.7033; appearances=5; neighbors LF010: 0.7377, LF013: 0.7014, LF014: 0.6999, RX003: 0.6995, SA002: 0.6783
- RX003: mean top-5=0.6861; appearances=2; neighbors LF010: 0.7747, RX002: 0.6995, LF013: 0.6660, LF009: 0.6537, LF014: 0.6367
- SA001: mean top-5=0.7840; appearances=16; neighbors PR019: 0.8116, SA014: 0.8087, PR016: 0.7719, SA019: 0.7710, PR001: 0.7568
- SA002: mean top-5=0.7104; appearances=5; neighbors PR016: 0.7966, PR030: 0.6973, SA006: 0.6935, SA008: 0.6840, LF009: 0.6803
- SA003: mean top-5=0.7766; appearances=15; neighbors PR022: 0.8001, SA032: 0.7980, PR012: 0.7968, PR010: 0.7440, SA009: 0.7440
- SA004: mean top-5=0.7498; appearances=4; neighbors PR003: 0.8436, PR001: 0.7637, SA014: 0.7284, SA001: 0.7215, SA003: 0.6919
- SA006: mean top-5=0.7328; appearances=15; neighbors SA033: 0.7627, SA005: 0.7399, SA008: 0.7274, LF006: 0.7198, LF009: 0.7143
- SA007: mean top-5=0.7308; appearances=3; neighbors SA009: 0.7472, SA003: 0.7412, PR002: 0.7321, PR028: 0.7319, PR012: 0.7016
- SA008: mean top-5=0.7209; appearances=8; neighbors PR028: 0.7352, LF008: 0.7280, SA006: 0.7274, SA009: 0.7125, SA033: 0.7013
- SA009: mean top-5=0.7211; appearances=7; neighbors SA007: 0.7472, SA003: 0.7440, SA008: 0.7125, PR012: 0.7016, PR015: 0.7003
- SA010: mean top-5=0.7116; appearances=5; neighbors SA032: 0.7269, PR001: 0.7138, PR022: 0.7093, SA003: 0.7066, SA001: 0.7016
- SA011: mean top-5=0.6901; appearances=0; neighbors PR012: 0.7528, SA032: 0.7059, SA003: 0.6660, PR022: 0.6633, PR015: 0.6624
- SA014: mean top-5=0.7574; appearances=9; neighbors SA001: 0.8087, PR019: 0.7680, PR003: 0.7540, SA004: 0.7284, SA019: 0.7280
- SA016: mean top-5=0.6530; appearances=5; neighbors LF023: 0.6942, SA023: 0.6825, SA036: 0.6427, LF024: 0.6355, OP003: 0.6103
- SA018: mean top-5=0.7048; appearances=4; neighbors OP009: 0.7776, SA015: 0.7108, SA024: 0.7010, PR021: 0.6691, SA028: 0.6657
- SA019: mean top-5=0.7396; appearances=7; neighbors SA001: 0.7710, PR017: 0.7430, PR001: 0.7357, SA014: 0.7280, PR003: 0.7203
- SA022: mean top-5=0.6717; appearances=3; neighbors SA024: 0.7433, SA020: 0.7153, OP003: 0.6780, SA033: 0.6144, LF026: 0.6076
- SA024: mean top-5=0.7254; appearances=12; neighbors SA023: 0.7525, SA022: 0.7433, OP003: 0.7123, SA015: 0.7122, LF026: 0.7065
- SA025: mean top-5=0.6438; appearances=2; neighbors OP016: 0.7432, OP005: 0.6516, LF026: 0.6357, SA027: 0.6118, OP004: 0.5767
- SA026: mean top-5=0.6403; appearances=1; neighbors SA027: 0.6895, OP004: 0.6663, SA006: 0.6229, SA036: 0.6140, OP003: 0.6086
- SA027: mean top-5=0.7209; appearances=7; neighbors OP005: 0.7980, OP018: 0.7486, OP002: 0.6916, SA026: 0.6895, SA036: 0.6769
- SA029: mean top-5=0.6556; appearances=0; neighbors SA024: 0.6932, OP004: 0.6669, LF026: 0.6434, SA018: 0.6434, OP011: 0.6313
- SA031: mean top-5=0.6096; appearances=0; neighbors SA006: 0.6433, LF008: 0.6248, LF007: 0.5947, SA032: 0.5935, PR012: 0.5916
- SA032: mean top-5=0.7670; appearances=11; neighbors PR012: 0.8081, SA003: 0.7980, PR022: 0.7915, SA010: 0.7269, PR021: 0.7103
- SA033: mean top-5=0.7247; appearances=12; neighbors SA006: 0.7627, SA005: 0.7194, PR004: 0.7185, LF014: 0.7145, LF006: 0.7084
- SA036: mean top-5=0.7120; appearances=14; neighbors OP005: 0.7444, OP004: 0.7200, OP018: 0.7177, OP011: 0.7009, SA027: 0.6769

## text-embedding-3-small / B

108 chunks; 1536 dimensions. Near-duplicate pairs (cosine ≥ .95): 0. Exact text duplicate groups: 0.

Candidates require human review. Different topic labels do not establish a defect. Broad chunks: top 5% neighbor frequency and at least 3 neighbor topics. Cross-topic: at least 3 neighbor topics and 2 neighbors with a different ID prefix. No source content or vectors were removed or changed.

### Outliers

- LF002: mean top-5=0.4841; appearances=2; neighbors LF022: 0.5353, OP014: 0.5077, SA036: 0.4777, LF003: 0.4544, SA025: 0.4454
- LF012: mean top-5=0.4651; appearances=0; neighbors LF011: 0.5071, LF008: 0.4696, LF001: 0.4652, LF013: 0.4470, SA033: 0.4366
- OP006: mean top-5=0.4947; appearances=2; neighbors SA036: 0.5402, SA025: 0.4914, SA028: 0.4905, OP014: 0.4813, PR014: 0.4702
- OP016: mean top-5=0.4765; appearances=0; neighbors SA025: 0.5481, SA035: 0.4755, OP006: 0.4570, PR020: 0.4529, SA036: 0.4487
- PR031: mean top-5=0.4916; appearances=0; neighbors SA024: 0.5231, PR034: 0.5054, PR027: 0.4855, SA022: 0.4771, OP003: 0.4670
- SA035: mean top-5=0.5033; appearances=2; neighbors SA015: 0.5154, LF014: 0.5151, SA023: 0.5039, SA025: 0.4945, SA033: 0.4874

### Broad/common chunks

- OP003: mean top-5=0.6090; appearances=11; neighbors SA022: 0.6334, LF026: 0.6329, SA029: 0.6109, SA024: 0.6052, SA036: 0.5627
- PR004: mean top-5=0.6315; appearances=12; neighbors SA010: 0.6409, PR028: 0.6350, PR013: 0.6322, SA007: 0.6319, SA005: 0.6174
- PR030: mean top-5=0.6225; appearances=14; neighbors PR025: 0.6337, LF001: 0.6267, PR028: 0.6263, RX001: 0.6213, PR011: 0.6044
- RX001: mean top-5=0.6134; appearances=16; neighbors SA006: 0.6288, PR030: 0.6213, SA002: 0.6162, RX002: 0.6041, LF013: 0.5966
- SA003: mean top-5=0.6241; appearances=15; neighbors SA007: 0.6610, PR012: 0.6262, PR004: 0.6169, SA012: 0.6158, SA017: 0.6008
- SA022: mean top-5=0.6122; appearances=11; neighbors SA024: 0.6520, OP003: 0.6334, SA020: 0.6101, LF020: 0.5830, LF017: 0.5828
- SA024: mean top-5=0.6190; appearances=11; neighbors SA029: 0.6526, SA022: 0.6520, OP003: 0.6052, LF026: 0.6017, PR005: 0.5837
- SA033: mean top-5=0.5931; appearances=11; neighbors SA012: 0.6284, LF014: 0.6267, SA005: 0.5775, PR028: 0.5676, PR016: 0.5654
- SA036: mean top-5=0.5783; appearances=16; neighbors LF022: 0.5969, SA015: 0.5930, OP005: 0.5768, OP003: 0.5627, SA034: 0.5619

### Cross-topic neighborhoods

- LF001: mean top-5=0.6299; appearances=7; neighbors SA001: 0.6969, SA014: 0.6421, PR030: 0.6267, PR001: 0.6122, PR003: 0.5715
- LF002: mean top-5=0.4841; appearances=2; neighbors LF022: 0.5353, OP014: 0.5077, SA036: 0.4777, LF003: 0.4544, SA025: 0.4454
- LF003: mean top-5=0.5248; appearances=2; neighbors LF001: 0.5406, PR030: 0.5385, LF013: 0.5210, SA006: 0.5145, SA031: 0.5092
- LF004: mean top-5=0.5754; appearances=3; neighbors LF013: 0.6348, LF009: 0.5805, LF020: 0.5628, OP003: 0.5539, RX001: 0.5449
- LF005: mean top-5=0.5535; appearances=4; neighbors SA015: 0.6025, LF023: 0.5716, SA036: 0.5478, LF022: 0.5272, LF007: 0.5183
- LF006: mean top-5=0.5762; appearances=8; neighbors PR016: 0.5880, RX001: 0.5809, SA002: 0.5806, LF020: 0.5665, SA011: 0.5648
- LF007: mean top-5=0.5317; appearances=3; neighbors OP008: 0.5657, OP014: 0.5561, LF005: 0.5183, LF013: 0.5113, PR014: 0.5072
- LF008: mean top-5=0.5914; appearances=7; neighbors SA009: 0.6140, SA002: 0.6023, LF011: 0.5935, LF013: 0.5838, RX001: 0.5632
- LF009: mean top-5=0.5669; appearances=5; neighbors LF013: 0.6094, LF004: 0.5805, RX002: 0.5623, LF010: 0.5454, PR026: 0.5369
- LF010: mean top-5=0.6033; appearances=5; neighbors LF013: 0.6499, PR025: 0.6304, PR030: 0.5822, RX003: 0.5770, PR011: 0.5768
- LF011: mean top-5=0.5693; appearances=4; neighbors LF008: 0.5935, SA009: 0.5852, SA008: 0.5613, SA002: 0.5560, PR016: 0.5504
- LF013: mean top-5=0.6154; appearances=9; neighbors LF010: 0.6499, LF004: 0.6348, LF009: 0.6094, RX001: 0.5966, PR030: 0.5864
- LF014: mean top-5=0.5614; appearances=6; neighbors SA033: 0.6267, SA026: 0.5475, LF006: 0.5465, LF008: 0.5453, SA020: 0.5412
- LF016: mean top-5=0.5338; appearances=0; neighbors LF017: 0.5554, LF015: 0.5508, SA033: 0.5279, RX001: 0.5177, LF008: 0.5171
- LF020: mean top-5=0.5812; appearances=6; neighbors LF019: 0.6107, SA022: 0.5830, LF026: 0.5765, SA024: 0.5692, LF006: 0.5665
- LF022: mean top-5=0.5358; appearances=3; neighbors SA036: 0.5969, LF002: 0.5353, LF005: 0.5272, SA034: 0.5106, LF025: 0.5091
- LF023: mean top-5=0.5688; appearances=5; neighbors SA015: 0.6001, LF005: 0.5716, LF015: 0.5713, SA016: 0.5518, LF021: 0.5495
- LF024: mean top-5=0.5300; appearances=1; neighbors LF018: 0.5858, LF014: 0.5360, LF008: 0.5304, SA023: 0.5160, SA035: 0.4817
- LF025: mean top-5=0.5283; appearances=4; neighbors SA023: 0.5416, SA034: 0.5392, SA026: 0.5255, SA036: 0.5205, SA016: 0.5146
- LF026: mean top-5=0.6032; appearances=9; neighbors OP003: 0.6329, SA025: 0.6208, SA024: 0.6017, SA022: 0.5816, SA029: 0.5791
- OP001: mean top-5=0.6068; appearances=6; neighbors PR006: 0.6495, OP008: 0.6416, OP015: 0.6103, PR014: 0.5925, OP018: 0.5399
- OP002: mean top-5=0.5235; appearances=2; neighbors OP018: 0.5978, OP001: 0.5204, LF026: 0.5198, OP011: 0.5197, PR006: 0.4598
- OP003: mean top-5=0.6090; appearances=11; neighbors SA022: 0.6334, LF026: 0.6329, SA029: 0.6109, SA024: 0.6052, SA036: 0.5627
- OP004: mean top-5=0.5155; appearances=0; neighbors PR030: 0.5522, LF020: 0.5214, RX001: 0.5172, SA029: 0.5026, PR013: 0.4840
- OP005: mean top-5=0.5517; appearances=2; neighbors SA027: 0.6027, SA036: 0.5768, LF026: 0.5594, SA026: 0.5198, SA025: 0.4996
- OP006: mean top-5=0.4947; appearances=2; neighbors SA036: 0.5402, SA025: 0.4914, SA028: 0.4905, OP014: 0.4813, PR014: 0.4702
- OP008: mean top-5=0.6218; appearances=6; neighbors OP015: 0.6606, PR014: 0.6580, OP001: 0.6416, PR006: 0.5831, LF007: 0.5657
- OP009: mean top-5=0.5318; appearances=3; neighbors SA018: 0.5936, SA027: 0.5208, SA034: 0.5182, SA026: 0.5142, OP003: 0.5123
- OP011: mean top-5=0.5330; appearances=3; neighbors OP018: 0.5740, SA018: 0.5672, OP002: 0.5197, SA029: 0.5048, SA036: 0.4995
- OP014: mean top-5=0.5085; appearances=3; neighbors LF007: 0.5561, PR014: 0.5182, LF002: 0.5077, OP006: 0.4813, OP015: 0.4791
- OP015: mean top-5=0.5940; appearances=5; neighbors OP008: 0.6606, PR014: 0.6133, OP001: 0.6103, SA033: 0.5458, LF026: 0.5398
- OP016: mean top-5=0.4765; appearances=0; neighbors SA025: 0.5481, SA035: 0.4755, OP006: 0.4570, PR020: 0.4529, SA036: 0.4487
- OP018: mean top-5=0.5677; appearances=5; neighbors OP002: 0.5978, SA027: 0.5927, OP011: 0.5740, OP001: 0.5399, SA018: 0.5340
- PR001: mean top-5=0.6133; appearances=9; neighbors SA001: 0.6724, LF001: 0.6122, PR022: 0.6053, PR003: 0.5935, PR027: 0.5832
- PR002: mean top-5=0.5442; appearances=0; neighbors PR004: 0.5906, SA010: 0.5710, SA017: 0.5240, SA012: 0.5216, PR012: 0.5136
- PR003: mean top-5=0.6045; appearances=8; neighbors SA014: 0.6327, SA004: 0.6318, PR001: 0.5935, PR005: 0.5929, LF001: 0.5715
- PR004: mean top-5=0.6315; appearances=12; neighbors SA010: 0.6409, PR028: 0.6350, PR013: 0.6322, SA007: 0.6319, SA005: 0.6174
- PR005: mean top-5=0.5826; appearances=5; neighbors PR010: 0.6217, PR003: 0.5929, SA024: 0.5837, SA022: 0.5635, PR034: 0.5513
- PR006: mean top-5=0.5678; appearances=4; neighbors OP001: 0.6495, OP008: 0.5831, PR014: 0.5715, OP015: 0.5386, PR001: 0.4962
- PR009: mean top-5=0.5378; appearances=1; neighbors SA003: 0.5525, PR004: 0.5392, SA006: 0.5352, SA010: 0.5320, PR013: 0.5301
- PR010: mean top-5=0.5903; appearances=4; neighbors PR005: 0.6217, SA004: 0.6147, PR004: 0.5832, SA032: 0.5667, PR003: 0.5650
- PR011: mean top-5=0.5839; appearances=4; neighbors PR025: 0.6109, PR030: 0.6044, RX002: 0.5913, LF010: 0.5768, LF009: 0.5360
- PR012: mean top-5=0.6136; appearances=7; neighbors SA011: 0.6597, SA003: 0.6262, PR013: 0.6164, SA032: 0.6048, PR030: 0.5608
- PR013: mean top-5=0.5944; appearances=6; neighbors PR004: 0.6322, PR012: 0.6164, SA003: 0.5995, SA017: 0.5628, PR030: 0.5611
- PR014: mean top-5=0.6017; appearances=9; neighbors OP008: 0.6580, OP015: 0.6133, OP001: 0.5925, PR008: 0.5732, PR006: 0.5715
- PR015: mean top-5=0.5277; appearances=1; neighbors PR007: 0.5391, PR013: 0.5344, PR012: 0.5293, SA003: 0.5284, OP008: 0.5074
- PR016: mean top-5=0.6196; appearances=10; neighbors SA002: 0.7225, RX002: 0.6114, PR017: 0.6053, LF006: 0.5880, RX001: 0.5707
- PR017: mean top-5=0.5461; appearances=2; neighbors PR016: 0.6053, PR032: 0.5503, SA002: 0.5288, SA011: 0.5255, LF006: 0.5206
- PR018: mean top-5=0.5484; appearances=1; neighbors PR033: 0.5802, SA007: 0.5536, SA017: 0.5435, SA012: 0.5330, SA003: 0.5319
- PR019: mean top-5=0.5280; appearances=0; neighbors SA024: 0.5554, SA036: 0.5351, SA015: 0.5200, SA016: 0.5196, OP003: 0.5101
- PR022: mean top-5=0.6223; appearances=8; neighbors SA032: 0.6911, PR027: 0.6275, PR001: 0.6053, SA004: 0.5950, PR032: 0.5924
- PR025: mean top-5=0.6084; appearances=6; neighbors PR030: 0.6337, LF010: 0.6304, PR011: 0.6109, RX002: 0.6083, PR016: 0.5588
- PR026: mean top-5=0.5313; appearances=3; neighbors PR028: 0.5458, RX003: 0.5384, LF009: 0.5369, LF014: 0.5233, PR034: 0.5120
- PR027: mean top-5=0.5913; appearances=4; neighbors SA032: 0.6368, PR022: 0.6275, PR001: 0.5832, SA010: 0.5679, PR004: 0.5410
- PR028: mean top-5=0.6040; appearances=7; neighbors PR004: 0.6350, PR030: 0.6263, SA007: 0.6100, PR033: 0.5811, SA033: 0.5676
- PR030: mean top-5=0.6225; appearances=14; neighbors PR025: 0.6337, LF001: 0.6267, PR028: 0.6263, RX001: 0.6213, PR011: 0.6044
- PR031: mean top-5=0.4916; appearances=0; neighbors SA024: 0.5231, PR034: 0.5054, PR027: 0.4855, SA022: 0.4771, OP003: 0.4670
- PR032: mean top-5=0.5721; appearances=3; neighbors SA009: 0.6312, PR022: 0.5924, PR017: 0.5503, SA033: 0.5485, SA003: 0.5383
- PR033: mean top-5=0.5771; appearances=5; neighbors PR030: 0.5899, PR028: 0.5811, PR018: 0.5802, RX001: 0.5711, RX002: 0.5634
- PR034: mean top-5=0.5555; appearances=5; neighbors SA028: 0.5990, SA024: 0.5604, PR005: 0.5513, SA006: 0.5491, SA029: 0.5175
- RX001: mean top-5=0.6134; appearances=16; neighbors SA006: 0.6288, PR030: 0.6213, SA002: 0.6162, RX002: 0.6041, LF013: 0.5966
- RX002: mean top-5=0.6012; appearances=7; neighbors PR016: 0.6114, PR025: 0.6083, RX001: 0.6041, PR011: 0.5913, PR030: 0.5910
- RX003: mean top-5=0.5202; appearances=2; neighbors LF010: 0.5770, PR026: 0.5384, LF013: 0.5123, LF009: 0.4930, PR025: 0.4803
- SA001: mean top-5=0.6294; appearances=3; neighbors LF001: 0.6969, SA014: 0.6775, PR001: 0.6724, RX001: 0.5600, PR003: 0.5401
- SA002: mean top-5=0.6239; appearances=8; neighbors PR016: 0.7225, RX001: 0.6162, LF008: 0.6023, SA003: 0.5981, LF006: 0.5806
- SA003: mean top-5=0.6241; appearances=15; neighbors SA007: 0.6610, PR012: 0.6262, PR004: 0.6169, SA012: 0.6158, SA017: 0.6008
- SA004: mean top-5=0.5937; appearances=3; neighbors PR003: 0.6318, PR010: 0.6147, PR022: 0.5950, SA032: 0.5641, SA003: 0.5629
- SA006: mean top-5=0.5623; appearances=4; neighbors RX001: 0.6288, RX002: 0.5544, PR034: 0.5491, SA010: 0.5438, PR009: 0.5352
- SA007: mean top-5=0.6220; appearances=7; neighbors SA003: 0.6610, PR004: 0.6319, PR028: 0.6100, SA012: 0.6083, SA008: 0.5989
- SA009: mean top-5=0.5929; appearances=3; neighbors PR032: 0.6312, LF008: 0.6140, LF011: 0.5852, SA003: 0.5807, PR016: 0.5533
- SA010: mean top-5=0.6141; appearances=9; neighbors SA005: 0.6594, PR004: 0.6409, SA003: 0.5931, RX001: 0.5918, SA012: 0.5855
- SA011: mean top-5=0.5708; appearances=3; neighbors PR012: 0.6597, LF006: 0.5648, PR016: 0.5454, PR013: 0.5428, SA003: 0.5412
- SA013: mean top-5=0.5156; appearances=0; neighbors SA002: 0.5365, PR016: 0.5262, PR025: 0.5090, RX001: 0.5088, PR033: 0.4973
- SA014: mean top-5=0.6084; appearances=3; neighbors SA001: 0.6775, LF001: 0.6421, PR003: 0.6327, PR001: 0.5587, SA029: 0.5311
- SA015: mean top-5=0.5843; appearances=9; neighbors LF005: 0.6025, LF023: 0.6001, SA036: 0.5930, SA023: 0.5699, LF021: 0.5562
- SA018: mean top-5=0.5495; appearances=4; neighbors OP009: 0.5936, OP011: 0.5672, OP018: 0.5340, SA036: 0.5307, SA027: 0.5222
- SA022: mean top-5=0.6122; appearances=11; neighbors SA024: 0.6520, OP003: 0.6334, SA020: 0.6101, LF020: 0.5830, LF017: 0.5828
- SA023: mean top-5=0.5623; appearances=7; neighbors SA016: 0.5801, SA015: 0.5699, LF021: 0.5667, SA036: 0.5530, LF025: 0.5416
- SA024: mean top-5=0.6190; appearances=11; neighbors SA029: 0.6526, SA022: 0.6520, OP003: 0.6052, LF026: 0.6017, PR005: 0.5837
- SA025: mean top-5=0.5724; appearances=8; neighbors LF026: 0.6208, SA026: 0.5651, SA024: 0.5626, OP003: 0.5595, SA033: 0.5538
- SA026: mean top-5=0.5488; appearances=5; neighbors SA022: 0.5770, SA025: 0.5651, LF014: 0.5475, LF004: 0.5291, LF025: 0.5255
- SA027: mean top-5=0.5548; appearances=5; neighbors OP005: 0.6027, OP018: 0.5927, SA036: 0.5312, SA028: 0.5252, SA018: 0.5222
- SA028: mean top-5=0.5340; appearances=3; neighbors PR034: 0.5990, SA027: 0.5252, SA025: 0.5243, SA029: 0.5129, LF026: 0.5086
- SA029: mean top-5=0.5901; appearances=8; neighbors SA024: 0.6526, OP003: 0.6109, LF026: 0.5791, SA022: 0.5690, SA020: 0.5387
- SA031: mean top-5=0.5213; appearances=1; neighbors LF006: 0.5375, RX001: 0.5364, PR033: 0.5117, PR028: 0.5116, LF003: 0.5092
- SA032: mean top-5=0.6204; appearances=6; neighbors PR022: 0.6911, PR027: 0.6368, PR012: 0.6048, PR030: 0.6024, PR010: 0.5667
- SA033: mean top-5=0.5931; appearances=11; neighbors SA012: 0.6284, LF014: 0.6267, SA005: 0.5775, PR028: 0.5676, PR016: 0.5654
- SA034: mean top-5=0.5306; appearances=4; neighbors SA036: 0.5619, LF025: 0.5392, OP009: 0.5182, SA023: 0.5172, SA015: 0.5167
- SA036: mean top-5=0.5783; appearances=16; neighbors LF022: 0.5969, SA015: 0.5930, OP005: 0.5768, OP003: 0.5627, SA034: 0.5619

## text-embedding-3-small / C

108 chunks; 1536 dimensions. Near-duplicate pairs (cosine ≥ .95): 0. Exact text duplicate groups: 0.

Candidates require human review. Different topic labels do not establish a defect. Broad chunks: top 5% neighbor frequency and at least 3 neighbor topics. Cross-topic: at least 3 neighbor topics and 2 neighbors with a different ID prefix. No source content or vectors were removed or changed.

### Outliers

- LF022: mean top-5=0.5494; appearances=1; neighbors LF005: 0.5917, LF023: 0.5655, OP004: 0.5445, LF026: 0.5245, LF002: 0.5209
- LF024: mean top-5=0.5519; appearances=1; neighbors SA016: 0.6052, LF008: 0.5666, LF018: 0.5311, SA023: 0.5302, LF026: 0.5265
- LF025: mean top-5=0.5723; appearances=2; neighbors SA034: 0.6053, SA023: 0.5808, LF023: 0.5760, SA024: 0.5539, SA020: 0.5456
- OP006: mean top-5=0.5384; appearances=1; neighbors OP005: 0.5568, SA016: 0.5454, OP014: 0.5444, SA025: 0.5296, OP008: 0.5159
- OP016: mean top-5=0.5106; appearances=1; neighbors SA025: 0.6399, OP006: 0.5052, SA035: 0.4879, PR020: 0.4739, OP005: 0.4460
- SA031: mean top-5=0.5695; appearances=0; neighbors SA006: 0.5924, PR019: 0.5666, OP015: 0.5645, LF007: 0.5632, SA001: 0.5607

### Broad/common chunks

- LF026: mean top-5=0.6575; appearances=14; neighbors OP003: 0.6811, SA024: 0.6805, OP005: 0.6601, OP011: 0.6450, OP004: 0.6210
- PR010: mean top-5=0.7068; appearances=12; neighbors PR009: 0.7322, PR012: 0.7173, SA003: 0.7164, PR005: 0.6899, PR003: 0.6780
- PR012: mean top-5=0.7423; appearances=12; neighbors SA011: 0.7592, SA032: 0.7550, PR022: 0.7421, SA003: 0.7379, PR010: 0.7173
- SA001: mean top-5=0.7455; appearances=16; neighbors PR019: 0.7838, SA014: 0.7598, PR001: 0.7299, SA019: 0.7279, SA010: 0.7262
- SA003: mean top-5=0.7357; appearances=18; neighbors PR022: 0.7750, SA032: 0.7459, PR012: 0.7379, PR010: 0.7164, SA010: 0.7034
- SA024: mean top-5=0.7286; appearances=14; neighbors SA023: 0.8115, SA022: 0.7694, SA020: 0.7038, LF026: 0.6805, OP003: 0.6781

### Cross-topic neighborhoods

- LF001: mean top-5=0.6521; appearances=4; neighbors LF012: 0.6622, LF003: 0.6544, LF005: 0.6497, SA014: 0.6478, SA001: 0.6463
- LF003: mean top-5=0.6154; appearances=2; neighbors LF002: 0.7095, LF001: 0.6544, SA006: 0.5833, LF004: 0.5714, PR034: 0.5583
- LF006: mean top-5=0.6672; appearances=9; neighbors LF008: 0.6957, OP003: 0.6819, LF014: 0.6662, LF017: 0.6488, OP015: 0.6435
- LF007: mean top-5=0.6397; appearances=3; neighbors OP014: 0.6946, LF008: 0.6537, LF006: 0.6393, OP015: 0.6058, SA006: 0.6052
- LF008: mean top-5=0.6701; appearances=7; neighbors LF006: 0.6957, SA008: 0.6807, LF010: 0.6729, LF007: 0.6537, OP015: 0.6475
- LF009: mean top-5=0.6859; appearances=6; neighbors PR034: 0.7171, LF004: 0.7036, SA006: 0.6737, SA002: 0.6728, RX002: 0.6620
- LF010: mean top-5=0.7115; appearances=7; neighbors LF011: 0.7467, RX003: 0.7222, LF013: 0.7154, PR025: 0.6964, RX002: 0.6769
- LF011: mean top-5=0.6895; appearances=5; neighbors LF010: 0.7467, PR025: 0.7001, LF012: 0.6861, LF013: 0.6704, PR030: 0.6444
- LF012: mean top-5=0.6080; appearances=2; neighbors LF011: 0.6861, LF001: 0.6622, SA014: 0.5815, LF004: 0.5650, PR016: 0.5455
- LF013: mean top-5=0.6914; appearances=6; neighbors LF010: 0.7154, LF014: 0.7028, RX002: 0.6956, PR025: 0.6726, LF011: 0.6704
- LF014: mean top-5=0.6760; appearances=5; neighbors LF013: 0.7028, PR025: 0.6973, LF006: 0.6662, RX002: 0.6606, PR027: 0.6532
- LF019: mean top-5=0.6403; appearances=2; neighbors LF020: 0.7619, LF021: 0.7255, SA015: 0.5871, SA024: 0.5654, LF026: 0.5615
- LF020: mean top-5=0.6427; appearances=2; neighbors LF019: 0.7619, LF021: 0.7010, LF017: 0.5977, SA020: 0.5774, SA015: 0.5754
- LF023: mean top-5=0.5783; appearances=3; neighbors SA016: 0.6379, LF025: 0.5760, LF022: 0.5655, SA023: 0.5584, SA015: 0.5538
- LF024: mean top-5=0.5519; appearances=1; neighbors SA016: 0.6052, LF008: 0.5666, LF018: 0.5311, SA023: 0.5302, LF026: 0.5265
- LF025: mean top-5=0.5723; appearances=2; neighbors SA034: 0.6053, SA023: 0.5808, LF023: 0.5760, SA024: 0.5539, SA020: 0.5456
- LF026: mean top-5=0.6575; appearances=14; neighbors OP003: 0.6811, SA024: 0.6805, OP005: 0.6601, OP011: 0.6450, OP004: 0.6210
- OP001: mean top-5=0.6485; appearances=4; neighbors PR006: 0.6894, OP015: 0.6618, OP008: 0.6356, PR014: 0.6337, PR010: 0.6221
- OP003: mean top-5=0.6713; appearances=9; neighbors LF006: 0.6819, LF026: 0.6811, SA024: 0.6781, SA020: 0.6626, OP004: 0.6530
- OP004: mean top-5=0.6238; appearances=8; neighbors OP003: 0.6530, SA036: 0.6417, LF026: 0.6210, LF006: 0.6022, OP014: 0.6013
- OP005: mean top-5=0.6240; appearances=5; neighbors SA027: 0.6840, LF026: 0.6601, OP011: 0.6197, SA036: 0.5850, OP018: 0.5712
- OP006: mean top-5=0.5384; appearances=1; neighbors OP005: 0.5568, SA016: 0.5454, OP014: 0.5444, SA025: 0.5296, OP008: 0.5159
- OP008: mean top-5=0.6424; appearances=5; neighbors OP015: 0.6990, PR014: 0.6544, OP001: 0.6356, OP014: 0.6351, LF026: 0.5881
- OP009: mean top-5=0.6375; appearances=3; neighbors SA018: 0.7174, OP011: 0.6499, OP018: 0.6216, LF026: 0.6129, OP003: 0.5859
- OP011: mean top-5=0.6326; appearances=6; neighbors OP009: 0.6499, LF026: 0.6450, OP018: 0.6371, OP005: 0.6197, SA018: 0.6114
- OP014: mean top-5=0.6361; appearances=4; neighbors LF007: 0.6946, OP008: 0.6351, OP015: 0.6303, PR014: 0.6194, OP004: 0.6013
- OP015: mean top-5=0.6698; appearances=8; neighbors OP008: 0.6990, PR014: 0.6768, OP001: 0.6618, SA020: 0.6585, OP003: 0.6529
- OP016: mean top-5=0.5106; appearances=1; neighbors SA025: 0.6399, OP006: 0.5052, SA035: 0.4879, PR020: 0.4739, OP005: 0.4460
- PR001: mean top-5=0.7437; appearances=9; neighbors PR003: 0.7819, PR020: 0.7621, SA001: 0.7299, SA004: 0.7260, PR017: 0.7187
- PR002: mean top-5=0.6400; appearances=0; neighbors SA004: 0.6525, PR022: 0.6392, SA003: 0.6384, PR005: 0.6368, PR004: 0.6333
- PR003: mean top-5=0.7584; appearances=7; neighbors SA004: 0.8489, PR001: 0.7819, PR005: 0.7265, SA001: 0.7256, SA014: 0.7093
- PR004: mean top-5=0.6813; appearances=5; neighbors PR012: 0.7008, PR028: 0.6928, SA003: 0.6862, SA033: 0.6662, PR005: 0.6602
- PR012: mean top-5=0.7423; appearances=12; neighbors SA011: 0.7592, SA032: 0.7550, PR022: 0.7421, SA003: 0.7379, PR010: 0.7173
- PR014: mean top-5=0.6675; appearances=6; neighbors PR013: 0.6905, OP015: 0.6768, PR010: 0.6613, OP008: 0.6544, PR005: 0.6542
- PR016: mean top-5=0.6927; appearances=3; neighbors PR019: 0.7799, SA002: 0.7324, SA001: 0.6988, SA014: 0.6290, PR001: 0.6231
- PR018: mean top-5=0.6437; appearances=1; neighbors PR010: 0.6666, PR009: 0.6597, PR019: 0.6453, SA015: 0.6302, SA012: 0.6168
- PR019: mean top-5=0.7397; appearances=11; neighbors SA001: 0.7838, PR016: 0.7799, SA014: 0.7408, SA015: 0.7016, PR017: 0.6926
- PR020: mean top-5=0.6992; appearances=4; neighbors PR001: 0.7621, SA035: 0.7394, PR021: 0.6768, SA001: 0.6656, SA019: 0.6520
- PR021: mean top-5=0.6506; appearances=1; neighbors PR020: 0.6768, SA003: 0.6746, SA018: 0.6350, SA032: 0.6332, PR005: 0.6332
- PR022: mean top-5=0.7113; appearances=9; neighbors SA003: 0.7750, PR012: 0.7421, PR001: 0.6863, SA010: 0.6854, SA032: 0.6677
- PR025: mean top-5=0.7104; appearances=8; neighbors PR030: 0.7466, PR029: 0.7119, LF011: 0.7001, LF014: 0.6973, LF010: 0.6964
- PR027: mean top-5=0.6530; appearances=3; neighbors SA010: 0.6919, PR029: 0.6598, LF014: 0.6532, PR022: 0.6303, PR028: 0.6299
- PR030: mean top-5=0.6836; appearances=3; neighbors PR025: 0.7466, PR026: 0.7280, LF010: 0.6530, PR028: 0.6462, LF011: 0.6444
- PR032: mean top-5=0.6284; appearances=0; neighbors SA004: 0.6487, PR003: 0.6462, PR022: 0.6454, SA003: 0.6013, PR012: 0.6002
- PR034: mean top-5=0.6701; appearances=3; neighbors LF009: 0.7171, PR011: 0.7151, SA002: 0.6526, SA006: 0.6444, SA032: 0.6212
- RX001: mean top-5=0.6363; appearances=2; neighbors SA008: 0.6649, SA009: 0.6462, LF008: 0.6419, SA019: 0.6223, SA001: 0.6064
- RX002: mean top-5=0.6716; appearances=6; neighbors LF013: 0.6956, LF010: 0.6769, SA002: 0.6626, LF009: 0.6620, LF014: 0.6606
- RX003: mean top-5=0.6541; appearances=1; neighbors LF010: 0.7222, RX002: 0.6472, LF013: 0.6420, SA002: 0.6396, PR025: 0.6193
- SA001: mean top-5=0.7455; appearances=16; neighbors PR019: 0.7838, SA014: 0.7598, PR001: 0.7299, SA019: 0.7279, SA010: 0.7262
- SA002: mean top-5=0.6855; appearances=8; neighbors PR016: 0.7324, SA006: 0.6873, LF009: 0.6728, SA008: 0.6678, LF004: 0.6673
- SA003: mean top-5=0.7357; appearances=18; neighbors PR022: 0.7750, SA032: 0.7459, PR012: 0.7379, PR010: 0.7164, SA010: 0.7034
- SA004: mean top-5=0.7445; appearances=5; neighbors PR003: 0.8489, SA014: 0.7280, PR001: 0.7260, SA001: 0.7238, SA003: 0.6959
- SA010: mean top-5=0.6971; appearances=5; neighbors SA001: 0.7262, SA003: 0.7034, PR027: 0.6919, PR022: 0.6854, SA032: 0.6787
- SA011: mean top-5=0.6957; appearances=3; neighbors PR012: 0.7592, SA032: 0.7263, SA003: 0.6924, PR022: 0.6564, PR015: 0.6442
- SA014: mean top-5=0.7280; appearances=9; neighbors SA001: 0.7598, PR019: 0.7408, SA004: 0.7280, PR003: 0.7093, SA019: 0.7023
- SA016: mean top-5=0.6561; appearances=6; neighbors SA023: 0.7290, SA036: 0.6768, LF023: 0.6379, SA024: 0.6314, LF024: 0.6052
- SA019: mean top-5=0.7061; appearances=8; neighbors SA001: 0.7279, PR017: 0.7240, SA014: 0.7023, PR019: 0.6903, PR001: 0.6859
- SA024: mean top-5=0.7286; appearances=14; neighbors SA023: 0.8115, SA022: 0.7694, SA020: 0.7038, LF026: 0.6805, OP003: 0.6781
- SA027: mean top-5=0.6205; appearances=4; neighbors OP005: 0.6840, SA026: 0.6194, SA036: 0.6141, OP018: 0.5962, SA025: 0.5890
- SA029: mean top-5=0.6247; appearances=0; neighbors SA018: 0.6448, SA024: 0.6366, SA019: 0.6340, LF026: 0.6174, OP011: 0.5906
- SA031: mean top-5=0.5695; appearances=0; neighbors SA006: 0.5924, PR019: 0.5666, OP015: 0.5645, LF007: 0.5632, SA001: 0.5607
- SA032: mean top-5=0.7147; appearances=8; neighbors PR012: 0.7550, SA003: 0.7459, SA011: 0.7263, SA010: 0.6787, PR022: 0.6677
- SA035: mean top-5=0.6644; appearances=4; neighbors PR020: 0.7394, SA024: 0.6646, SA023: 0.6602, SA017: 0.6354, PR019: 0.6224
- SA036: mean top-5=0.6344; appearances=6; neighbors SA016: 0.6768, OP004: 0.6417, SA034: 0.6240, SA018: 0.6148, LF026: 0.6148

