/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef OQ_PRESENT_POLICY_H
#define OQ_PRESENT_POLICY_H

/* Backend-independent presentation choices. FIFO is the mandatory fallback. */
typedef enum {
    OQ_PRESENT_FIFO,
    OQ_PRESENT_IMMEDIATE,
    OQ_PRESENT_MAILBOX,
    OQ_PRESENT_FIFO_RELAXED
} oqPresentMode_t;

static inline oqPresentMode_t OQ_SelectPresentMode(int interval, unsigned supported)
{
    if (interval == 0 && (supported & (1u << OQ_PRESENT_IMMEDIATE)))
        return OQ_PRESENT_IMMEDIATE;
    if ((interval == 0 || interval == 2) && (supported & (1u << OQ_PRESENT_MAILBOX)))
        return OQ_PRESENT_MAILBOX;
    if (interval <= 0 && (supported & (1u << OQ_PRESENT_FIFO_RELAXED)))
        return OQ_PRESENT_FIFO_RELAXED;
    return OQ_PRESENT_FIFO;
}

#endif
