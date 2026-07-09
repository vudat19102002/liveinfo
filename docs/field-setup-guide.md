# Huong dan thiet lap field

## 1. Field la gi
Field la mot don vi noi dung doc lap. Moi field co nguon rieng, policy rieng va cac moc lich giao noi dung rieng.

## 2. Mot field can nhap nhung gi
De mot field co the chay duoc, nguoi quan ly can cau hinh 4 nhom thong tin:

- Thong tin field
  - Ten field
  - Mo ta ngan
  - Nguoi hoac nhom phu trach
- Nguon du lieu
  - Ten nguon
  - Loai nguon
  - Cach thu thap
  - Do uu tien
  - Trang thai bat/tat
- Policy
  - Bo loc noi dung
  - Quy tac uu tien
  - Quy tac bien tap
- Schedule slots
  - Ten moc lich
  - Gio deadline
  - Mui gio
  - Target dau ra
  - Thoi gian cutoff
  - Cua so thu thap
  - Thoi gian nhin lai de tranh trung tin

## 3. Quy tac ve nguon
- Moi field tu quan ly nguon rieng
- Chi nguon dang bat moi duoc dung
- Moi nguon phai co loai nguon va cach thu thap ro rang
- Nguon thu nghiem chi nen dung de tham khao hoac discovery
- Khong nen de nguon thu nghiem la nguon publish chinh duy nhat

## 4. Quy tac ve policy
Policy la phan bat buoc cua field.

Mot policy toi thieu can co:
- It nhat 1 bo loc noi dung
- It nhat 1 quy tac uu tien
- It nhat 1 quy tac bien tap

Neu policy chua du cau truc, field se khong duoc kich hoat.
Neu policy van dung duoc nhung con mong, he thong se dua ra luu y va goi y cai thien.

## 5. Quy tac ve lich
Moi field co the co nhieu moc lich.
Moi moc lich can co:
- Gio deadline
- Mui gio
- Target dau ra
- Cutoff
- Cua so thu thap

He thong se tu tinh:
- collection_end_at = deadline_at - cutoff
- collection_start_at = collection_end_at - collection_window

Cac moc lich co the chong nhau. He thong se xu ly tranh trung tin o tang chon bai va publish.

## 6. Khi nao field duoc kich hoat
Field chi duoc kich hoat khi:
- Co it nhat 1 nguon dang bat
- Policy hop le ve cau truc
- Co it nhat 1 moc lich dang bat
- Cau hinh lich hop le

Neu chua du dieu kien, he thong se khong cho kich hoat va se chi ro dang thieu gi.

## 7. He thong se phan hoi nhu the nao
He thong se tra ve 3 nhom thong tin de ho tro nguoi dung:

- Van de
  - La nhung muc dang chan kich hoat hoac chan chay
- Luu y
  - La nhung diem chua tot nhung chua chan chay
- Goi y
  - La nhung de xuat de field on dinh hon khi van hanh that

Nguyen tac message:
- ngan
- de hieu
- noi ro dang thieu gi
- noi ro can lam gi tiep

## 8. Cac thao tac self-service da co
Nguoi quan ly field hien co the tu thao tac cac phan sau:

- Field
  - xem thong tin field
  - sua field
  - kich hoat field
  - tam dung field
- Nguon
  - xem danh sach nguon
  - them nguon
  - sua nguon
  - bat/tat nguon
  - xoa nguon
- Moc lich
  - xem danh sach moc lich
  - them moc lich
  - sua moc lich
  - bat/tat moc lich
  - xoa moc lich
- Setup workspace
  - xem readiness
  - xem tong hop policy
  - xem danh sach nguon
  - xem danh sach moc lich

`GET /fields/{id}/setup` hien tra ve:
- `field`
- `sources`
- `schedule_slots`
- `policy_summary`
- `readiness`

`policy_summary` giup nhin nhanh:
- field dang co bao nhieu bo loc noi dung
- bao nhieu quy tac uu tien
- bao nhieu quy tac bien tap
- nhom nao dang thieu
- da co hard_block chua
- da co examples chua

## 9. Cac trang thai co ban cua field
- draft: dang cau hinh
- active: dang san sang va duoc phep chay
- paused: tam dung
- inactive: khong van hanh binh thuong

## 10. Nguyen tac van hanh
He thong uu tien khong publish hon la publish sai.

Neu:
- thieu cau hinh toi thieu
- noi dung chac chan sai
- output khong dat yeu cau

thi he thong se dung an toan, khong publish tu dong, va cho nguoi van hanh xu ly thu cong neu can.

Neu noi dung chi dang nghi ngo, he thong nen dua vao manual review thay vi tu dong reject.
