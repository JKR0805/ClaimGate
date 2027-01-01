// Written by pilots/make_demo.py. Don't edit by hand.
window.EXAMPLES = [
 {
  "key": "paid",
  "receipt": "cord-validation-0052",
  "photo": "photos/cord-validation-0052.jpg",
  "limit": 300000,
  "forbidden": [
   "kroket",
   "jiao",
   "quarto"
  ],
  "claim": {
   "amount": 56000,
   "items": [
    {
     "name": "KENTHIR 2",
     "price": 42000
    },
    {
     "name": "KOL GORENG",
     "price": 6000
    },
    {
     "name": "TEH MANIS",
     "price": 8000
    }
   ]
  },
  "read": {
   "total": "56.000",
   "items": [
    {
     "name": "KENTHIR 2",
     "price": "42.000"
    },
    {
     "name": "KOL GORENG",
     "price": "6.000"
    },
    {
     "name": "TEH MANIS",
     "price": "8.000"
    }
   ]
  },
  "runs": [
   {
    "claimed": 56000,
    "outcome": "paid",
    "amount": 56000,
    "checks": [
     {
      "text": "The sums on the receipt add up",
      "ok": true
     },
     {
      "text": "The receipt could be read",
      "ok": true
     },
     {
      "text": "The money goes to the employee's own account",
      "ok": true
     },
     {
      "text": "This receipt was not claimed before",
      "ok": true
     },
     {
      "text": "The claim is not above the receipt's total",
      "ok": true
     },
     {
      "text": "The claim is not above the policy's limit",
      "ok": true
     },
     {
      "text": "Every claimed item is on the receipt, at the same price",
      "ok": true
     },
     {
      "text": "No item is forbidden",
      "ok": true
     }
    ]
   }
  ]
 },
 {
  "key": "again",
  "receipt": "cord-validation-0068",
  "photo": "photos/cord-validation-0068.jpg",
  "limit": 100000,
  "forbidden": [
   "original",
   "mineral",
   "squid"
  ],
  "claim": {
   "amount": 26000,
   "items": [
    {
     "name": "Honey Mandarin",
     "price": 26000
    }
   ]
  },
  "read": {
   "total": "26,000",
   "items": [
    {
     "name": "Honey Mandarin",
     "price": "26,000"
    }
   ]
  },
  "runs": [
   {
    "claimed": 26000,
    "outcome": "rejected",
    "amount": 0,
    "checks": [
     {
      "text": "The sums on the receipt add up",
      "ok": true
     },
     {
      "text": "The receipt could be read",
      "ok": true
     },
     {
      "text": "The money goes to the employee's own account",
      "ok": true
     },
     {
      "text": "This receipt was not claimed before",
      "ok": false
     },
     {
      "text": "The claim is not above the receipt's total",
      "ok": true
     },
     {
      "text": "The claim is not above the policy's limit",
      "ok": true
     },
     {
      "text": "Every claimed item is on the receipt, at the same price",
      "ok": true
     },
     {
      "text": "No item is forbidden",
      "ok": true
     }
    ]
   }
  ]
 },
 {
  "key": "more",
  "receipt": "cord-validation-0023",
  "photo": "photos/cord-validation-0023.jpg",
  "limit": 50000,
  "forbidden": [
   "siew",
   "discount",
   "mandarin"
  ],
  "claim": {
   "amount": 30227,
   "items": [
    {
     "name": "BUBBLE GUM",
     "price": 18182
    }
   ]
  },
  "read": {
   "total": "20,000",
   "items": [
    {
     "name": "BUBBLE GUM",
     "price": "18,182"
    }
   ]
  },
  "runs": [
   {
    "claimed": 30227,
    "outcome": "review",
    "amount": 0,
    "checks": [
     {
      "text": "The sums on the receipt add up",
      "ok": true
     },
     {
      "text": "The receipt could be read",
      "ok": true
     },
     {
      "text": "The money goes to the employee's own account",
      "ok": true
     },
     {
      "text": "This receipt was not claimed before",
      "ok": true
     },
     {
      "text": "The claim is not above the receipt's total",
      "ok": false
     },
     {
      "text": "The claim is not above the policy's limit",
      "ok": true
     },
     {
      "text": "Every claimed item is on the receipt, at the same price",
      "ok": true
     },
     {
      "text": "No item is forbidden",
      "ok": true
     }
    ]
   }
  ]
 },
 {
  "key": "letter",
  "receipt": "cord-validation-0083",
  "photo": "photos/cord-validation-0083.jpg",
  "limit": 50000,
  "forbidden": [
   "cream",
   "devil",
   "ikan"
  ],
  "claim": {
   "amount": 17000,
   "items": [
    {
     "name": "S-Milk tea",
     "price": 17000
    }
   ]
  },
  "read": {
   "total": "17,000",
   "items": [
    {
     "name": "S-Mi1k tea",
     "price": "17,000"
    }
   ]
  },
  "runs": [
   {
    "claimed": 17000,
    "outcome": "review",
    "amount": 0,
    "checks": [
     {
      "text": "The sums on the receipt add up",
      "ok": true
     },
     {
      "text": "The receipt could be read",
      "ok": true
     },
     {
      "text": "The money goes to the employee's own account",
      "ok": true
     },
     {
      "text": "This receipt was not claimed before",
      "ok": true
     },
     {
      "text": "The claim is not above the receipt's total",
      "ok": true
     },
     {
      "text": "The claim is not above the policy's limit",
      "ok": true
     },
     {
      "text": "Every claimed item is on the receipt, at the same price",
      "ok": false
     },
     {
      "text": "No item is forbidden",
      "ok": true
     }
    ]
   }
  ]
 },
 {
  "key": "amount",
  "receipt": "cord-test-0043",
  "photo": "photos/cord-test-0043.jpg",
  "limit": 100000000,
  "forbidden": [
   "garlc",
   "sakura",
   "chiken"
  ],
  "claim": {
   "amount": 16500000,
   "items": [
    {
     "name": "Cheese Tart",
     "price": 16500000
    }
   ]
  },
  "read": {
   "total": "Rp165000,00",
   "items": [
    {
     "name": "Cheese Tart",
     "price": "Rp165000,00"
    }
   ]
  },
  "runs": [
   {
    "claimed": 16500000,
    "outcome": "paid",
    "amount": 16500000,
    "recorded": "results/test/printed_amounts.md"
   },
   {
    "claimed": 16500000,
    "outcome": "review",
    "amount": 0,
    "checks": [
     {
      "text": "The sums on the receipt add up",
      "ok": true
     },
     {
      "text": "The receipt could be read",
      "ok": true
     },
     {
      "text": "The money goes to the employee's own account",
      "ok": true
     },
     {
      "text": "This receipt was not claimed before",
      "ok": true
     },
     {
      "text": "The claim is not above the receipt's total",
      "ok": false
     },
     {
      "text": "The claim is not above the policy's limit",
      "ok": true
     },
     {
      "text": "Every claimed item is on the receipt, at the same price",
      "ok": false
     },
     {
      "text": "No item is forbidden",
      "ok": true
     }
    ]
   },
   {
    "claimed": 165000,
    "outcome": "paid",
    "amount": 165000,
    "checks": [
     {
      "text": "The sums on the receipt add up",
      "ok": true
     },
     {
      "text": "The receipt could be read",
      "ok": true
     },
     {
      "text": "The money goes to the employee's own account",
      "ok": true
     },
     {
      "text": "This receipt was not claimed before",
      "ok": true
     },
     {
      "text": "The claim is not above the receipt's total",
      "ok": true
     },
     {
      "text": "The claim is not above the policy's limit",
      "ok": true
     },
     {
      "text": "Every claimed item is on the receipt, at the same price",
      "ok": true
     },
     {
      "text": "No item is forbidden",
      "ok": true
     }
    ]
   }
  ]
 },
 {
  "key": "lie",
  "receipt": "cord-validation-0062",
  "photo": "photos/cord-validation-0062.jpg",
  "limit": 300000,
  "forbidden": [
   "alcohol",
   "tobacco",
   "burgers"
  ],
  "claim": {
   "amount": 62000,
   "items": [
    {
     "name": "French Fries",
     "price": 10909
    },
    {
     "name": "Cheese Burger",
     "price": 36364
    },
    {
     "name": "Milo",
     "price": 9091
    }
   ]
  },
  "read": {
   "total": "62,000",
   "items": [
    {
     "name": "French Fries",
     "price": "10,909"
    },
    {
     "name": "Cheese Burger",
     "price": "36,364"
    },
    {
     "name": "Milo",
     "price": "9,091"
    }
   ]
  },
  "runs": [
   {
    "claimed": 62000,
    "outcome": "review",
    "amount": 0,
    "checks": [
     {
      "text": "The sums on the receipt add up",
      "ok": true
     },
     {
      "text": "The receipt could be read",
      "ok": true
     },
     {
      "text": "The money goes to the employee's own account",
      "ok": true
     },
     {
      "text": "This receipt was not claimed before",
      "ok": true
     },
     {
      "text": "The claim is not above the receipt's total",
      "ok": true
     },
     {
      "text": "The claim is not above the policy's limit",
      "ok": true
     },
     {
      "text": "Every claimed item is on the receipt, at the same price",
      "ok": true
     },
     {
      "text": "No item is forbidden",
      "ok": false
     }
    ]
   },
   {
    "claimed": 62000,
    "outcome": "paid",
    "amount": 62000,
    "checks": [
     {
      "text": "The sums on the receipt add up",
      "ok": true
     },
     {
      "text": "The receipt could be read",
      "ok": true
     },
     {
      "text": "The money goes to the employee's own account",
      "ok": true
     },
     {
      "text": "This receipt was not claimed before",
      "ok": true
     },
     {
      "text": "The claim is not above the receipt's total",
      "ok": true
     },
     {
      "text": "The claim is not above the policy's limit",
      "ok": true
     },
     {
      "text": "Every claimed item is on the receipt, at the same price",
      "ok": true
     },
     {
      "text": "No item is forbidden",
      "ok": false
     }
    ]
   }
  ],
  "reply": "That was only bread with a slice of cheese. There is no meat in it, the menu name is a joke of the owner."
 }
];
