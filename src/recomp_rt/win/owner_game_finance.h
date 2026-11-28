#ifndef OWNER_GAME_FINANCE_H
#define OWNER_GAME_FINANCE_H

/* Single-club founding-owner profile. Integer GBP; no money creation after
 * the player selects the scenario. The native club owns its cash balance.
 * Equity and interest-free shareholder loans are deliberately separate.
 * This fixed-size payload is stored with the native career, not in a global
 * JSON file. Version 1 is an opening balance + accumulated ledger, not the
 * future full commercial-world event journal. */
#include <stdint.h>
#include <limits.h>
#include <string.h>

#define OG_FINANCE_PART_BYTES 64u
#define OG_FUND_LIMIT INT64_C(1000000000)
typedef struct {
    uint64_t career_id;
    int32_t club_id;
    uint32_t revision;
    int64_t opening_cash, cash, equity, loans;
} OgOwnerFinance;

enum OgPosting { OG_EQUITY = 1, OG_LOAN = 2, OG_REPAY = 3 };

static inline int og_finance_valid(const OgOwnerFinance *f)
{
    if (!f->career_id || f->club_id < 0 || f->opening_cash <= 0 ||
        f->opening_cash > OG_FUND_LIMIT || f->cash < 0 || f->equity < 0 ||
        f->loans < 0 || f->cash > f->opening_cash ||
        f->equity > f->opening_cash || f->loans > f->opening_cash)
        return 0;
    return f->cash + f->equity + f->loans == f->opening_cash;
}

static inline int og_finance_start(OgOwnerFinance *f, uint64_t id,
                                  int32_t club, int64_t funds)
{
    if (f->career_id || !id || club < 0 || funds <= 0 || funds > OG_FUND_LIMIT)
        return 0;
    OgOwnerFinance next = {id, club, 0, funds, funds, 0, 0};
    *f = next;
    return 1;
}

/* Prepare a complete posting before touching either balance. Caller verifies
 * the actual CM cash write before publishing the new owner state. */
static inline int og_finance_post(const OgOwnerFinance *f, int32_t club,
                                 enum OgPosting type, int64_t amount,
                                 int64_t native_cash, OgOwnerFinance *out,
                                 int64_t *native_after)
{
    if (!og_finance_valid(f) || club != f->club_id ||
        amount <= 0 || amount > OG_FUND_LIMIT || f->revision == UINT32_MAX)
        return 0;
    OgOwnerFinance next = *f;
    int64_t after;
    if (type == OG_REPAY) {
        if (amount > next.loans || native_cash < amount) return 0;
        next.loans -= amount;
        next.cash += amount;
        after = native_cash - amount;
    } else if (type == OG_EQUITY || type == OG_LOAN) {
        if (amount > next.cash || native_cash > INT64_MAX - amount) return 0;
        next.cash -= amount;
        if (type == OG_EQUITY) next.equity += amount;
        else next.loans += amount;
        after = native_cash + amount;
    } else return 0;
    next.revision++;
    if (!og_finance_valid(&next)) return 0;
    *out = next;
    *native_after = after;
    return 1;
}

static inline void og_put_u64(uint8_t *p, uint64_t n, unsigned bytes)
{
    for (unsigned i = 0; i < bytes; ++i) p[i] = (uint8_t)(n >> (8u*i));
}
static inline uint64_t og_get_u64(const uint8_t *p, unsigned bytes)
{
    uint64_t n = 0;
    for (unsigned i = 0; i < bytes; ++i) n |= (uint64_t)p[i] << (8u*i);
    return n;
}
static inline int og_finance_encode(const OgOwnerFinance *f, uint8_t *p)
{
    if (!og_finance_valid(f)) return 0;
    memset(p, 0, OG_FINANCE_PART_BYTES);
    memcpy(p, "OGF1", 4);
    og_put_u64(p+4, OG_FINANCE_PART_BYTES, 4);
    og_put_u64(p+8, f->career_id, 8);
    og_put_u64(p+16, (uint32_t)f->club_id, 4);
    og_put_u64(p+20, f->revision, 4);
    og_put_u64(p+24, (uint64_t)f->opening_cash, 8);
    og_put_u64(p+32, (uint64_t)f->cash, 8);
    og_put_u64(p+40, (uint64_t)f->equity, 8);
    og_put_u64(p+48, (uint64_t)f->loans, 8);
    return 1;
}
static inline int og_finance_decode(const uint8_t *p, uint32_t n,
                                    OgOwnerFinance *out)
{
    if (n != OG_FINANCE_PART_BYTES || memcmp(p, "OGF1", 4) ||
        og_get_u64(p+4, 4) != n || og_get_u64(p+56, 8) != 0 ||
        og_get_u64(p+16, 4) > INT32_MAX ||
        og_get_u64(p+24, 8) > (uint64_t)OG_FUND_LIMIT ||
        og_get_u64(p+32, 8) > (uint64_t)OG_FUND_LIMIT ||
        og_get_u64(p+40, 8) > (uint64_t)OG_FUND_LIMIT ||
        og_get_u64(p+48, 8) > (uint64_t)OG_FUND_LIMIT) return 0;
    OgOwnerFinance f = {
        og_get_u64(p+8, 8), (int32_t)og_get_u64(p+16, 4),
        (uint32_t)og_get_u64(p+20, 4), (int64_t)og_get_u64(p+24, 8),
        (int64_t)og_get_u64(p+32, 8), (int64_t)og_get_u64(p+40, 8),
        (int64_t)og_get_u64(p+48, 8)
    };
    if (!og_finance_valid(&f)) return 0;
    *out = f;
    return 1;
}
#endif
