import type { SymptomId } from "./contracts";

// Every word on the patient screen, one set per language. The words are fixed here, never translated live,
// so they can't change between runs. English is the checked source.
//
// NOT YET CHECKED BY A FLUENT SPEAKER: the Hindi was drafted by an AI assistant on Dec 11, 2026, then reviewed
// string by string for where it appears on screen. Symptom labels name the feeling the way a patient would say it
// (काँपना, not कँपकँपी, which suggests shivering from cold). Have a fluent speaker read all of it before a patient
// or family sees it (issue #25).

export type PatientLanguage = "en" | "hi";

export type PatientText = {
  hello: (name: string) => string;
  question: string;
  emergency: string;
  callBell: string;
  language: string;
  symptoms: string;
  more: string;
  selected: (count: number) => string;
  speak: string;
  stop: string;
  recording: string;
  starting: string;
  writing: string;
  checking: string;
  tryAgain: string;
  placeholder: string;
  message: string;
  meal: string;
  all: string;
  some: string;
  none: string;
  reporter: string;
  me: string;
  family: string;
  send: string;
  sent: string;
  sentAt: (time: string) => string;
  labels: Record<SymptomId, string> | null;
};

export const patientText: Record<PatientLanguage, PatientText> = {
  en: {
    hello: (name) => name ? `Hi ${name}` : "Hi",
    question: "How are you feeling?",
    emergency: "Emergency?",
    callBell: "Press your call bell.",
    language: "Language",
    symptoms: "Symptoms",
    more: "More",
    selected: (count) => `${count} selected`,
    speak: "Speak",
    stop: "Stop",
    recording: "Recording",
    starting: "Starting the microphone…",
    writing: "Writing down your words…",
    checking: "Checking your words…",
    tryAgain: "Try again",
    placeholder: "Or type how you feel",
    message: "Your message",
    meal: "Did you eat your last meal?",
    all: "All",
    some: "Some",
    none: "None",
    reporter: "Who is reporting?",
    me: "Me",
    family: "Family member",
    send: "Send to your nurse",
    sent: "Sent",
    sentAt: (time) => `Report sent at ${time}.`,
    // English uses the labels in lib/symptoms.ts.
    labels: null
  },
  hi: {
    hello: (name) => name ? `नमस्ते ${name}` : "नमस्ते",
    question: "आप कैसा महसूस कर रहे हैं?",
    emergency: "तुरंत मदद चाहिए?",
    callBell: "कॉल बेल दबाएँ।",
    language: "भाषा",
    symptoms: "लक्षण",
    more: "अधिक",
    selected: (count) => count === 1 ? "1 चुना गया" : `${count} चुने गए`,
    speak: "बोलें",
    stop: "रोकें",
    recording: "रिकॉर्ड हो रहा है",
    starting: "माइक्रोफ़ोन चालू हो रहा है…",
    writing: "आपकी बात लिखी जा रही है…",
    checking: "आपकी बात जाँची जा रही है…",
    tryAgain: "फिर से कोशिश करें",
    placeholder: "यहाँ लिखें कि आप कैसा महसूस कर रहे हैं",
    message: "आपका संदेश",
    meal: "आपने पिछला खाना कितना खाया?",
    all: "पूरा",
    some: "थोड़ा",
    none: "बिल्कुल नहीं",
    reporter: "कौन बता रहा है?",
    me: "मैं",
    family: "परिवार का सदस्य",
    send: "नर्स को भेजें",
    sent: "भेज दिया गया",
    sentAt: (time) => `आपकी रिपोर्ट ${time} पर भेज दी गई।`,
    labels: {
      trembling: "काँपना",
      sweating: "पसीना आना",
      palpitations: "दिल तेज़ धड़कना",
      hunger: "बहुत भूख लगना",
      confusion: "उलझन होना",
      drowsiness: "बहुत नींद आना",
      anxiety: "घबराहट होना",
      nausea: "जी मिचलाना",
      tingling: "झुनझुनी होना",
      "difficulty-concentrating": "ध्यान लगाने में दिक्कत",
      weakness: "कमज़ोरी लगना",
      "vision-changes": "देखने में दिक्कत",
      "slurred-speech": "बोलने में दिक्कत",
      headache: "सिरदर्द",
      dizziness: "चक्कर आना"
    }
  }
};
