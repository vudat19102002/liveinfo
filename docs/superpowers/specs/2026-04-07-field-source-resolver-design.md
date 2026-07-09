# Field Source Resolver Design

**Goal:** Dong bo collector runtime voi control plane moi de automation that su dung `field_sources` manager-facing lam nguon uu tien, nhung van giu tuong thich cho field legacy dang dung `package_sources`.

## Van de
Control plane moi cho manager cau hinh nguon qua `field_sources`, nhung collector runtime hien tai chi doc `package_sources`. He qua la manager setup nhin nhu da xong nhung full automation runtime khong su dung dung cau hinh moi.

## Nguyen tac thiet ke
- `field_sources` la source of truth moi cho field manager-facing.
- Collector uu tien `field_sources` khi co nguon active map duoc sang runtime.
- Collector fallback `package_sources` neu field chua co `field_sources` hop le, de khong lam gay field legacy.
- Chi map truoc truong hop can thiet cho runtime that hien nay:
  - `platform=web`
  - `source_kind=rss`
  - `collection_method=rss_then_crawl`
- Nguon `field_sources` khong map duoc se bi skip an toan, khong crash collector.

## Thiet ke ky thuat
### Runtime source resolver
Them mot lop resolver trong collector orchestrator:
- nap package kem ca `sources` va `field_sources`
- bien `field_sources` hop le thanh runtime source dang tuong thich voi adapter RSS hien tai
- neu co it nhat mot runtime source tu `field_sources`, dung tap nay va bo qua `package_sources` manual
- neu khong co runtime source tu `field_sources`, fallback logic cu: `package_sources` + ai discovered sources

### Mapping ban dau
Mapping toi thieu:
- `field_sources.platform == web`
- `field_sources.source_kind == rss`
- `field_sources.collection_method == rss_then_crawl`
=> tao runtime source co:
- `source_type = rss`
- `source_url = entry_value`
- `source_name = source_name`
- `is_active = enabled`
- `discovered_by_ai = false`

### Unsupported sources
Neu `field_source` active nhung chua map duoc:
- skip
- log warning ro loai source khong duoc collector runtime ho tro
- khong fail package collect

## Testing
Can khoa 4 case:
1. field chi co `field_sources` RSS -> collector persist raw article thanh cong
2. field legacy chi co `package_sources` -> collector van chay nhu cu
3. field co ca `field_sources` va `package_sources` -> uu tien `field_sources`
4. field co `field_sources` unsupported -> skip an toan, fallback ve `package_sources` neu co

## Non-goals
- Chua dual-write giua `field_sources` va `package_sources`
- Chua map day du X/Facebook/Telegram/API provider
- Chua doi engine discovery flow
