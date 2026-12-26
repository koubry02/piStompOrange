/* The Pickup block's named targets, from UIUC's pickup measurements (scripts/pickup-test/named.py,
 * uiuc_named.csv): each family's loaded resonance and whether it hums-cancels with two coils.
 * Never edit by hand. */
#define PK_NAMED 10
static const float PK_NAMED_F0[PK_NAMED] = { 3768, 3106, 3630, 3185, 3745, 3368, 2974, 4111, 3030, 2406 };
static const float PK_NAMED_Q[PK_NAMED] = { 1.35f, 1.05f, 1.10f, 2.50f, 1.10f, 1.70f, 1.55f, 1.90f, 1.45f, 1.30f };
static const int PK_NAMED_HB[PK_NAMED] = { 0, 0, 0, 0, 1, 1, 1, 1, 1, 0 };
/* 50s single coil, Tele bridge, Tele neck, Jazzmaster, Noiseless single, Mini humbucker, PAF humbucker, Firebird, Gretsch style, Vintage P90 */
