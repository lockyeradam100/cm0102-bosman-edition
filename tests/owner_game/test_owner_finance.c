#include "owner_game_finance.h"
#include <assert.h>
#include <stdio.h>
int main(void)
{
    OgOwnerFinance f = {0}, next, loaded = {0};
    int64_t club = 27414714, after;
    uint8_t data[OG_FINANCE_PART_BYTES];
    assert(og_finance_start(&f, 19, 295, 10000000));
    assert(!og_finance_start(&f, 20, 295, 10000000));
    assert(!og_finance_post(&f, 296, OG_EQUITY, 1, club, &next, &after));
    assert(!og_finance_post(&f, 295, OG_LOAN, 10000001, club, &next, &after));
    assert(!og_finance_post(&f, 295, OG_LOAN, 1, INT64_MAX, &next, &after));
    assert(!og_finance_post(&f, 295, OG_REPAY, 1, club, &next, &after));
    assert(og_finance_post(&f, 295, OG_EQUITY, 3000000, club, &next, &after));
    assert(f.cash == 10000000 && next.cash == 7000000 && next.equity == 3000000);
    assert(after == club + 3000000);
    f = next; club = after;
    assert(og_finance_post(&f, 295, OG_LOAN, 5000000, club, &next, &after));
    f = next; club = after;
    assert(f.cash == 2000000 && f.equity == 3000000 && f.loans == 5000000);
    assert(!og_finance_post(&f, 295, OG_LOAN, 2000001, club, &next, &after));
    assert(!og_finance_post(&f, 295, OG_REPAY, 5000001, club, &next, &after));
    assert(!og_finance_post(&f, 295, OG_REPAY, 1, 0, &next, &after));
    assert(og_finance_post(&f, 295, OG_REPAY, 1000000, club, &next, &after));
    f = next; club = after;
    assert(f.cash == 3000000 && f.loans == 4000000 && f.revision == 3);
    assert(club == 34414714);
    assert(og_finance_encode(&f, data));
    assert(og_finance_decode(data, sizeof data, &loaded));
    assert(loaded.career_id == f.career_id && loaded.club_id == f.club_id &&
           loaded.revision == 3 && loaded.cash == f.cash && loaded.equity == f.equity &&
           loaded.loans == f.loans);
    assert(!og_finance_decode(data, sizeof data-1, &loaded));
    data[32] ^= 1;
    assert(!og_finance_decode(data, sizeof data, &loaded));
    assert(loaded.cash == f.cash);
    data[32] ^= 1;
    data[4] = 0;
    assert(!og_finance_decode(data, sizeof data, &loaded));
    puts("PASS owner finance: funded equity/loan/repayment, rejection, career identity, binary round trip");
    return 0;
}
