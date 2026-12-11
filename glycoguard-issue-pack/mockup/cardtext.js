/* The bedside card's words, one set per language. English is the checked source.
   NOT YET CHECKED BY A SPEAKER: the Hindi and Punjabi were drafted by an AI assistant on Dec 11.
   Have a fluent speaker read both before a patient or family sees them (issue P1).
   Rule for every language: no number about the patient, no tier, no risk wording. */
(function (root) {
  var LANGS = {"en": "English", "hi": "हिन्दी", "pa": "ਪੰਜਾਬੀ"};
  var TEXT = {
    "en": {
      "lang": "en-CA",
      "heading": "We are watching your sugar tonight",
      "checksNight": "Your next check is at 7:30 am, before breakfast. A small finger prick.",
      "checksExtra": "Next checks: 11:30 pm and 2:30 am. A small finger prick. We may wake you.",
      "checksRoutine": "We check your sugar before meals and at bedtime. A small finger prick.",
      "feel": "Feel any of these? Tap it.",
      "shaky": "Shaky",
      "sweaty": "Sweaty",
      "heart_pounding": "Heart pounding",
      "very_hungry": "Very hungry",
      "confused": "Confused",
      "hard_to_wake": "Hard to wake",
      "toldBefore": "Tapping a picture tells your nurse. It does not call them.",
      "toldAfter": "Your nurse can see this and will check your sugar sooner.",
      "call": "Call my nurse",
      "calling": "Calling your nurse",
      "waiting": "Waiting for them to answer.",
      "coming": "Your nurse is coming",
      "stay": "Stay in bed.",
      "cancel": "Cancel",
      "urgentBold": "Hard to wake, or can't swallow?",
      "urgentRest": "Use the call bell or shout for help now.",
      "listen": "Listen",
      "listenText": "We are watching your sugar tonight. If you feel shaky, sweaty, very hungry, confused, or your heart is pounding, tap the picture. To call your nurse, press the big button."
    },
    "hi": {
      "lang": "hi-IN",
      "heading": "आज रात हम आपकी शुगर पर नज़र रख रहे हैं",
      "checksNight": "आपकी अगली जाँच सुबह 7:30 बजे, नाश्ते से पहले होगी। उँगली में छोटी सी चुभन।",
      "checksExtra": "अगली जाँच: रात 11:30 बजे और 2:30 बजे। उँगली में छोटी सी चुभन। हम आपको जगा सकते हैं।",
      "checksRoutine": "हम खाने से पहले और सोते समय आपकी शुगर जाँचते हैं। उँगली में छोटी सी चुभन।",
      "feel": "इनमें से कुछ महसूस हो रहा है? उस पर दबाएँ।",
      "shaky": "कँपकँपी",
      "sweaty": "पसीना",
      "heart_pounding": "दिल तेज़ धड़कना",
      "very_hungry": "बहुत भूख",
      "confused": "उलझन",
      "hard_to_wake": "जगाना मुश्किल",
      "toldBefore": "तस्वीर दबाने से आपकी नर्स को पता चलता है। इससे नर्स को बुलावा नहीं जाता।",
      "toldAfter": "आपकी नर्स यह देख सकती हैं और आपकी शुगर जल्दी जाँचेंगी।",
      "call": "नर्स को बुलाएँ",
      "calling": "नर्स को बुलाया जा रहा है",
      "waiting": "उनके जवाब का इंतज़ार है।",
      "coming": "आपकी नर्स आ रही हैं",
      "stay": "बिस्तर पर ही रहें।",
      "cancel": "रद्द करें",
      "urgentBold": "जगाना मुश्किल है, या निगल नहीं पा रहे?",
      "urgentRest": "अभी कॉल बेल दबाएँ या मदद के लिए आवाज़ लगाएँ।",
      "listen": "सुनें",
      "listenText": "आज रात हम आपकी शुगर पर नज़र रख रहे हैं। अगर कँपकँपी, पसीना, बहुत भूख, उलझन या दिल तेज़ धड़कना महसूस हो, तो तस्वीर दबाएँ। नर्स को बुलाने के लिए बड़ा बटन दबाएँ।"
    },
    "pa": {
      "lang": "pa-IN",
      "heading": "ਅੱਜ ਰਾਤ ਅਸੀਂ ਤੁਹਾਡੀ ਸ਼ੂਗਰ ਉੱਤੇ ਨਜ਼ਰ ਰੱਖ ਰਹੇ ਹਾਂ",
      "checksNight": "ਤੁਹਾਡੀ ਅਗਲੀ ਜਾਂਚ ਸਵੇਰੇ 7:30 ਵਜੇ, ਨਾਸ਼ਤੇ ਤੋਂ ਪਹਿਲਾਂ ਹੋਵੇਗੀ। ਉਂਗਲ ਵਿੱਚ ਛੋਟੀ ਜਿਹੀ ਚੁਭਣ।",
      "checksExtra": "ਅਗਲੀਆਂ ਜਾਂਚਾਂ: ਰਾਤ 11:30 ਵਜੇ ਅਤੇ 2:30 ਵਜੇ। ਉਂਗਲ ਵਿੱਚ ਛੋਟੀ ਜਿਹੀ ਚੁਭਣ। ਅਸੀਂ ਤੁਹਾਨੂੰ ਜਗਾ ਸਕਦੇ ਹਾਂ।",
      "checksRoutine": "ਅਸੀਂ ਖਾਣੇ ਤੋਂ ਪਹਿਲਾਂ ਅਤੇ ਸੌਣ ਵੇਲੇ ਤੁਹਾਡੀ ਸ਼ੂਗਰ ਜਾਂਚਦੇ ਹਾਂ। ਉਂਗਲ ਵਿੱਚ ਛੋਟੀ ਜਿਹੀ ਚੁਭਣ।",
      "feel": "ਇਨ੍ਹਾਂ ਵਿੱਚੋਂ ਕੁਝ ਮਹਿਸੂਸ ਹੋ ਰਿਹਾ ਹੈ? ਉਸ ਨੂੰ ਦਬਾਓ।",
      "shaky": "ਕੰਬਣੀ",
      "sweaty": "ਪਸੀਨਾ",
      "heart_pounding": "ਦਿਲ ਤੇਜ਼ ਧੜਕਣਾ",
      "very_hungry": "ਬਹੁਤ ਭੁੱਖ",
      "confused": "ਉਲਝਣ",
      "hard_to_wake": "ਜਗਾਉਣਾ ਔਖਾ",
      "toldBefore": "ਤਸਵੀਰ ਦਬਾਉਣ ਨਾਲ ਤੁਹਾਡੀ ਨਰਸ ਨੂੰ ਪਤਾ ਲੱਗਦਾ ਹੈ। ਇਸ ਨਾਲ ਨਰਸ ਨੂੰ ਬੁਲਾਇਆ ਨਹੀਂ ਜਾਂਦਾ।",
      "toldAfter": "ਤੁਹਾਡੀ ਨਰਸ ਇਹ ਦੇਖ ਸਕਦੀ ਹੈ ਅਤੇ ਤੁਹਾਡੀ ਸ਼ੂਗਰ ਜਲਦੀ ਜਾਂਚੇਗੀ।",
      "call": "ਨਰਸ ਨੂੰ ਬੁਲਾਓ",
      "calling": "ਨਰਸ ਨੂੰ ਬੁਲਾਇਆ ਜਾ ਰਿਹਾ ਹੈ",
      "waiting": "ਉਨ੍ਹਾਂ ਦੇ ਜਵਾਬ ਦੀ ਉਡੀਕ ਹੈ।",
      "coming": "ਤੁਹਾਡੀ ਨਰਸ ਆ ਰਹੀ ਹੈ",
      "stay": "ਬਿਸਤਰੇ ਉੱਤੇ ਹੀ ਰਹੋ।",
      "cancel": "ਰੱਦ ਕਰੋ",
      "urgentBold": "ਜਗਾਉਣਾ ਔਖਾ ਹੈ, ਜਾਂ ਨਿਗਲ ਨਹੀਂ ਸਕਦੇ?",
      "urgentRest": "ਹੁਣੇ ਕਾਲ ਬੈੱਲ ਦਬਾਓ ਜਾਂ ਮਦਦ ਲਈ ਆਵਾਜ਼ ਮਾਰੋ।",
      "listen": "ਸੁਣੋ",
      "listenText": "ਅੱਜ ਰਾਤ ਅਸੀਂ ਤੁਹਾਡੀ ਸ਼ੂਗਰ ਉੱਤੇ ਨਜ਼ਰ ਰੱਖ ਰਹੇ ਹਾਂ। ਜੇ ਕੰਬਣੀ, ਪਸੀਨਾ, ਬਹੁਤ ਭੁੱਖ, ਉਲਝਣ ਜਾਂ ਦਿਲ ਤੇਜ਼ ਧੜਕਣਾ ਮਹਿਸੂਸ ਹੋਵੇ, ਤਾਂ ਤਸਵੀਰ ਦਬਾਓ। ਨਰਸ ਨੂੰ ਬੁਲਾਉਣ ਲਈ ਵੱਡਾ ਬਟਨ ਦਬਾਓ।"
    }
  };
  var api = { LANGS: LANGS, TEXT: TEXT };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.CardText = api;
})(typeof window !== 'undefined' ? window : globalThis);
