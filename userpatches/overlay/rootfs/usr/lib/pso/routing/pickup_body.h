/* The Pickup block's Acoustic body, fitted by scripts/pickup-test/fit_body.py to an acoustic guitar as a
 * microphone hears it (median of GuitarSet's 360 takes, mic against pickup); within 0.5 dB. */
#define PK_BODY_HP 56.46
#define PK_BODY_SHELF_F 3569.3
#define PK_BODY_SHELF_DB 10.99
#define PK_BODY 10
static const double PK_BODY_F[PK_BODY] = { 105.8, 220.2, 1080.2, 1735.4, 2213.8, 653.6, 3410.0, 182.1, 267.4, 914.9 };
static const double PK_BODY_Q[PK_BODY] = { 7.016, 1.808, 7.342, 7.295, 8.527, 5.896, 1.723, 12.000, 11.179, 12.000 };
static const double PK_BODY_DB[PK_BODY] = { 16.00, 11.41, 11.41, 8.25, 8.03, -5.20, 4.06, 4.49, -12.00, -1.39 };
