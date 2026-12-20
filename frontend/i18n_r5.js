// ================= R5: MULTILINGUAL I18N (EN/TE/HI/TA/KN/ML/BN/OR), HD VOICE OUTPUT & 4-STEP ONBOARDING =================
(function () {
  const UI_LANG_KEY = 'pondproof_ui_lang';
  const ONBOARDING_DONE_KEY = 'pondproof_onboarding_done';
  const AUTO_SPEAK_KEY = 'pondproof_auto_speak';
  const SUPPORTED_LANGS = ['en', 'te', 'hi', 'ta', 'kn', 'ml', 'bn', 'or'];

  const TRANSLATIONS = {
    en: {
      login_title: 'Sign in',
      login_hint: 'Select your role to access the farm workspace',
      login_submit: 'Sign In',
      login_welcome: 'Precision Pond Intelligence',
      login_tagline: 'Continuous water quality telemetry, automated sensor diagnostics, and proactive oxygen alerts — protecting every harvest around the clock.',
      role_farmer: 'Farmer',
      role_technician: 'Technician',
      role_admin: 'Admin',
      nav_dashboard: 'Dashboard',
      nav_analytics: 'Analytics',
      nav_recommendations: 'AI Recommendations',
      nav_pond_doctor: 'Pond Doctor',
      nav_alerts: 'Alerts',
      nav_settings: 'Settings',
      nav_profile: 'Profile',
      nav_requirements: 'Requirements',
      nav_r4_security: 'Security & Audit',
      nav_logout: 'Logout',
      powered_by_ai: 'Powered by AI',
      sustainable_aqua: 'for Sustainable Aquaculture',
      welcome_farmer: 'Welcome, Farmer!',
      welcome_farmer_sub: 'Live pond monitoring, dissolved oxygen alerts & smart controls',
      welcome_tech: 'Technician Field Console',
      welcome_tech_sub: 'Sensor trust (R2), calibration diagnostics & recovery actions',
      welcome_admin: 'Farm Admin Security Console',
      welcome_admin_sub: 'Farm thresholds, RBAC governance & critical action audit log',
      btn_tour: 'Guide',
      btn_auto_speak: 'Auto Voice',
      siren_ready: 'Siren Ready',
      siren_armed: 'Siren Armed',
      btn_test_alarm: 'Test Alarm',
      waiting_status: 'Waiting',
      connected_status: 'Live',
      health_waiting_title: 'Waiting for Live Sensor Input',
      health_waiting_sub: 'Connect ESP32 via Wired USB (COM7) or Wi-Fi in Settings.',
      lbl_temp: 'Temperature',
      lbl_ph: 'pH Level',
      lbl_salinity: 'Salinity',
      lbl_turbidity: 'Turbidity',
      lbl_do: 'Dissolved O2',
      lbl_trends: 'Water Quality Trends',
      lbl_ai_sugg: 'AI Suggestions',
      lbl_listen: 'Listen',
      lbl_view_all: 'View All',
      lbl_rec_actions: 'Recommended Actions',
      lbl_recent_alerts: 'Recent Alerts',
      lbl_no_alerts: 'No alerts at the moment.',
      lbl_pond_health: 'Pond Health & Hardware',
      lbl_aerator_status: 'Aerator & Buoy Status',
      analytics_title: 'Detailed Water Quality Analytics',
      btn_export_csv: 'Export Live CSV',
      pd_title: 'Pond Doctor',
      pd_sub: 'Analyze your fish health with AI',
      pd_upload_head: 'Upload Fish Image',
      pd_analyze_btn: 'Analyze Fish',
      pd_reset_btn: 'Reset',
      alerts_title: 'Alert Log & Notifications',
      alerts_read_aloud: 'Read Latest Alert Aloud',
      alerts_mark_read: 'Mark All Read',
      settings_title: 'Pond Settings & Thresholds',
      profile_title: 'Farmer Profile & Pond Overview',
      req_title: 'Phase-2 Evaluation Requirements',
      r4_title: 'Farm Data Protection & Access Control',
      skip_to_main: 'Skip to main content',
    },
    te: {
      login_title: 'సైన్ ఇన్ చేయండి',
      login_hint: 'మీ ఫార్మ్ వర్క్‌స్పేస్‌కు వెళ్ళడానికి మీ పాత్రను ఎంచుకోండి',
      login_submit: 'లాగిన్ చేయండి',
      login_welcome: 'ప్రెసిషన్ పాండ్ ఇంటెలిజెన్స్',
      login_tagline: 'నిరంతర నీటి నాణ్యత టెలిమెట్రీ, ఆటోమేటెడ్ సెన్సార్ డయాగ్నోస్టిక్స్ మరియు ముందస్తు ఆక్సిజన్ హెచ్చరికలు — ప్రతి పంటకు 24 గంటల రక్షణ.',
      role_farmer: 'రైతు',
      role_technician: 'టెక్నీషియన్',
      role_admin: 'అడ్మిన్',
      nav_dashboard: 'డాష్‌బోర్డ్',
      nav_analytics: 'విశ్లేషణ & చర్యలు',
      nav_recommendations: 'AI సూచనలు',
      nav_pond_doctor: 'పాండ్ డాక్టర్',
      nav_alerts: 'హెచ్చరికలు',
      nav_settings: 'సెట్టింగులు',
      nav_profile: 'ప్రొఫైల్',
      nav_requirements: 'అవసరాలు (R1-R2)',
      nav_r4_security: 'భద్రత & ఆడిట్',
      nav_logout: 'లాగ్ అవుట్',
      powered_by_ai: 'AI శక్తితో',
      sustainable_aqua: 'సుస్థిర ఆక్వాకల్చర్ కోసం',
      welcome_farmer: 'స్వాగతం, రైతు సోదరా!',
      welcome_farmer_sub: 'చెరువు ప్రత్యక్ష పరిస్థితి, భద్రత మరియు తక్షణ చర్యలు',
      welcome_tech: 'టెక్నీషియన్ ఫీల్డ్ కన్సోల్',
      welcome_tech_sub: 'సెన్సార్ ట్రస్ట్ (R2), కాలిబ్రేషన్ & రికవరీ చర్యలు',
      welcome_admin: 'ఫార్మ్ అడ్మిన్ భద్రతా కన్సోల్',
      welcome_admin_sub: 'సురక్షిత పరిమితులు, RBAC నియంత్రణ & ఆడిట్ లాగ్',
      btn_tour: 'గైడ్',
      btn_auto_speak: 'ఆటో వాయిస్',
      siren_ready: 'సైరన్ సిద్ధం',
      siren_armed: 'సైరన్ ఆన్',
      btn_test_alarm: 'అలారం పరీక్ష',
      waiting_status: 'వేచి ఉంది',
      connected_status: 'లైవ్',
      health_waiting_title: 'లైవ్ సెన్సార్ డేటా కోసం వేచి ఉంది',
      health_waiting_sub: 'సెట్టింగులలో ESP32 USB లేదా Wi-Fi ద్వారా కనెక్ట్ చేయండి.',
      lbl_temp: 'ఉష్ణోగ్రత',
      lbl_ph: 'pH స్థాయి',
      lbl_salinity: 'లవణీయత (TDS)',
      lbl_turbidity: 'టర్బిడిటీ (మట్టి)',
      lbl_do: 'కరిగిన ఆక్సిజన్ (DO)',
      lbl_trends: 'నీటి నాణ్యత ధోరణులు',
      lbl_ai_sugg: 'AI సూచనలు',
      lbl_listen: 'వినండి',
      lbl_view_all: 'అన్నీ చూడండి',
      lbl_rec_actions: 'సూచించిన చర్యలు',
      lbl_recent_alerts: 'తాజా హెచ్చరికలు',
      lbl_no_alerts: 'ప్రస్తుతం ఎలాంటి హెచ్చరికలు లేవు.',
      lbl_pond_health: 'చెరువు ఆరోగ్యం & హార్డ్‌వేర్',
      lbl_aerator_status: 'ఏరేటర్ & బోయ్ స్థితి',
      analytics_title: 'వివరణాత్మక నీటి నాణ్యత విశ్లేషణ',
      btn_export_csv: 'CSV డౌన్‌లోడ్',
      pd_title: 'పాండ్ డాక్టర్',
      pd_sub: 'AI తో చేపల/రొయ్యల ఆరోగ్యాన్ని పరీక్షించండి',
      pd_upload_head: 'చేప ఫోటో అప్‌లోడ్ చేయండి',
      pd_analyze_btn: 'వ్యాధిని పరీక్షించండి',
      pd_reset_btn: 'రీసెట్',
      alerts_title: 'హెచ్చరికల జాబితా & సూచనలు',
      alerts_read_aloud: 'తాజా హెచ్చరికను బిగ్గరగా వినండి',
      alerts_mark_read: 'అన్నీ చదివినట్లు గుర్తించు',
      settings_title: 'చెరువు సెట్టింగులు & సురక్షిత పరిమితులు',
      profile_title: 'రైతు ప్రొఫైల్ & చెరువు సమాచారం',
      req_title: 'ఫేజ్-2 అవసరాలు',
      r4_title: 'ఫార్మ్ డేటా భద్రత & యాక్సెస్ నియంత్రణ',
      skip_to_main: 'ప్రధాన విషయానికి వెళ్లండి',
    },
    hi: {
      login_title: 'साइन इन करें',
      login_hint: 'फार्म वर्कस्पेस खोलने के लिए अपनी भूमिका चुनें',
      login_submit: 'लॉगिन करें',
      login_welcome: 'प्रिसिजन पॉन्ड इंटेलिजेंस',
      login_tagline: 'निरंतर जल गुणवत्ता टेलीमेट्री, स्वचालित सेंसर निदान और समय से पहले ऑक्सीजन अलर्ट — हर फसल की चौबीसों घंटे सुरक्षा।',
      role_farmer: 'किसान',
      role_technician: 'तकनीशियन',
      role_admin: 'एडमिन',
      nav_dashboard: 'डैशबोर्ड',
      nav_analytics: 'विश्लेषण और कार्रवाई',
      nav_recommendations: 'AI सुझाव',
      nav_pond_doctor: 'पॉन्ड डॉक्टर',
      nav_alerts: 'अलर्ट',
      nav_settings: 'सेटिंग्स',
      nav_profile: 'प्रोफ़ाइल',
      nav_requirements: 'आवश्यकताएँ (R1-R2)',
      nav_r4_security: 'सुरक्षा और ऑडिट',
      nav_logout: 'लॉग आउट',
      powered_by_ai: 'AI द्वारा संचालित',
      sustainable_aqua: 'टिकाऊ जलीय कृषि के लिए',
      welcome_farmer: 'स्वागत है, किसान भाई!',
      welcome_farmer_sub: 'तालाब की लाइव स्थिति, सुरक्षा और त्वरित कार्रवाई',
      welcome_tech: 'तकनीशियन फ़ील्ड कंसोल',
      welcome_tech_sub: 'सेंसर ट्रस्ट (R2), कैलिब्रेशन और रिकवरी जांच',
      welcome_admin: 'फ़ार्म एडमिन सुरक्षा कंसोल',
      welcome_admin_sub: 'सुरक्षित सीमाएं, RBAC नियंत्रण और ऑडिट लॉग',
      btn_tour: 'गाइड',
      btn_auto_speak: 'ऑटो आवाज़',
      siren_ready: 'सायरन तैयार',
      siren_armed: 'सायरन चालू',
      btn_test_alarm: 'टेस्ट अलार्म',
      waiting_status: 'प्रतीक्षा',
      connected_status: 'लाइव',
      health_waiting_title: 'लाइव सेंसर डेटा की प्रतीक्षा है',
      health_waiting_sub: 'सेटिंग्स में ESP32 USB या Wi-Fi से कनेक्ट करें।',
      lbl_temp: 'तापमान',
      lbl_ph: 'pH स्तर',
      lbl_salinity: 'लवणता (TDS)',
      lbl_turbidity: 'गंदलापन (Turbidity)',
      lbl_do: 'घुलित ऑक्सीजन (DO)',
      lbl_trends: 'जल गुणवत्ता रुझान',
      lbl_ai_sugg: 'AI सुझाव',
      lbl_listen: 'सुनें',
      lbl_view_all: 'सभी देखें',
      lbl_rec_actions: 'सुझाए गए कदम',
      lbl_recent_alerts: 'हाल के अलर्ट',
      lbl_no_alerts: 'फ़िलहाल कोई अलर्ट नहीं है।',
      lbl_pond_health: 'तालाब स्वास्थ्य और हार्डवेयर',
      lbl_aerator_status: 'एरेटर और बॉय स्थिति',
      analytics_title: 'विस्तृत जल गुणवत्ता विश्लेषण',
      btn_export_csv: 'CSV डाउनलोड',
      pd_title: 'पॉन्ड डॉक्टर',
      pd_sub: 'AI से मछली/झींगा स्वास्थ्य की जांच करें',
      pd_upload_head: 'मछली की फोटो अपलोड करें',
      pd_analyze_btn: 'स्वास्थ्य जांचें',
      pd_reset_btn: 'रीसेट',
      alerts_title: 'अलर्ट लॉग और सूचनाएं',
      alerts_read_aloud: 'नवीनतम अलर्ट सुनें',
      alerts_mark_read: 'सभी पढ़ा हुआ मानें',
      settings_title: 'तालाब सेटिंग्स और सीमाएं',
      profile_title: 'किसान प्रोफ़ाइल और तालाब विवरण',
      req_title: 'फ़ेज़-2 आवश्यकताएँ',
      r4_title: 'फ़ार्म डेटा सुरक्षा और एक्सेस नियंत्रण',
      skip_to_main: 'मुख्य सामग्री पर जाएँ',
    },
    ta: {
      login_title: 'உள்நுழையவும்',
      login_hint: 'உங்கள் பண்ணைப் பணியிடத்தை அணுக உங்கள் பங்கைத் தேர்ந்தெடுக்கவும்',
      login_submit: 'உள்நுழைக',
      login_welcome: 'துல்லியக் குள நுண்ணறிவு',
      login_tagline: 'தொடர்ச்சியான நீர் தரக் கண்காணிப்பு, தானியங்கி சென்சார் ஆய்வு மற்றும் முன்கூட்டிய ஆக்ஸிஜன் எச்சரிக்கைகள் — ஒவ்வொரு அறுவடைக்கும் முழுநேரப் பாதுகாப்பு.',
      role_farmer: 'விவசாயி',
      role_technician: 'தொழில்நுட்பர்',
      role_admin: 'நிர்வாகி',
      nav_dashboard: 'டாஷ்போர்டு',
      nav_analytics: 'பகுப்பாய்வு & செயல்',
      nav_recommendations: 'AI பரிந்துரைகள்',
      nav_pond_doctor: 'பாண்ட் டாக்டர்',
      nav_alerts: 'எச்சரிக்கைகள்',
      nav_settings: 'அமைப்புகள்',
      nav_profile: 'சுயவிவரம்',
      nav_requirements: 'தேவைகள் (R1-R2)',
      nav_r4_security: 'பாதுகாப்பு & தணிக்கை',
      nav_logout: 'வெளியேறு',
      welcome_farmer: 'நல்வரவு, விவசாயி நண்பரே!',
      welcome_farmer_sub: 'குளத்தின் நேரடி நிலை, பாதுகாப்பு மற்றும் விரைவான நடவடிக்கைகள்',
      welcome_tech: 'தொழில்நுட்பர் கன்சோல்',
      welcome_tech_sub: 'சென்சார் நம்பகத்தன்மை (R2) மற்றும் மீட்பு சோதனை',
      welcome_admin: 'பண்ணை நிர்வாக பாதுகாப்பு',
      welcome_admin_sub: 'பாதுகாப்பு வரம்புகள், RBAC மற்றும் தணிக்கை பதிவுகள்',
      btn_tour: 'வழிகாட்டி',
      btn_auto_speak: 'தானியங்கி குரல்',
      siren_ready: 'சைரன் தயார்',
      siren_armed: 'சைரன் ஆன்',
      btn_test_alarm: 'அலாரம் சோதனை',
      waiting_status: 'காத்திருக்கிறது',
      connected_status: 'நேரலை',
      health_waiting_title: 'நேரடி சென்சார் தகவலுக்காக காத்திருக்கிறது',
      health_waiting_sub: 'அமைப்புகளில் ESP32 USB அல்லது Wi-Fi வழியாக இணைக்கவும்.',
      lbl_temp: 'வெப்பநிலை',
      lbl_ph: 'pH அளவு',
      lbl_salinity: 'உப்புத்தன்மை (TDS)',
      lbl_turbidity: 'கலங்கல் தன்மை',
      lbl_do: 'கரைந்த ஆக்ஸிஜன் (DO)',
      lbl_trends: 'நீர் தரப் போக்குகள்',
      lbl_ai_sugg: 'AI பரிந்துரைகள்',
      lbl_listen: 'கேளுங்கள்',
      lbl_view_all: 'அனைத்தும்',
      lbl_rec_actions: 'பரிந்துரைக்கப்பட்ட செயல்கள்',
      lbl_recent_alerts: 'சமீபத்திய எச்சரிக்கைகள்',
      lbl_no_alerts: 'தற்போது எச்சரிக்கைகள் எதுவுமில்லை.',
      analytics_title: 'விரிவான நீர் தர பகுப்பாய்வு',
      btn_export_csv: 'CSV பதிவிறக்கம்',
      pd_title: 'பாண்ட் டாக்டர்',
      pd_sub: 'AI மூலம் மீன் ஆரோக்கியத்தை பரிசோதிக்கவும்',
      alerts_title: 'எச்சரிக்கை பதிவு & அறிவிப்புகள்',
      alerts_read_aloud: 'சமீபத்திய எச்சரிக்கையை கேளுங்கள்',
      alerts_mark_read: 'அனைத்தும் படித்ததாக குறி',
      settings_title: 'குளம் அமைப்புகள் & வரம்புகள்',
      profile_title: 'விவசாயி சுயவிவரம்',
      req_title: 'மதிப்பீட்டு தேவைகள்',
      r4_title: 'பண்ணை தரவு பாதுகாப்பு & அணுகல் கட்டுப்பாடு',
      skip_to_main: 'முதன்மை உள்ளடக்கத்திற்கு செல்',
    },
    kn: {
      login_title: 'ಸೈನ್ ಇನ್ ಮಾಡಿ',
      login_hint: 'ನಿಮ್ಮ ಫಾರ್ಮ್ ಕಾರ್ಯಕ್ಷೇತ್ರವನ್ನು ಪ್ರವೇಶಿಸಲು ಪಾತ್ರವನ್ನು ಆಯ್ಕೆಮಾಡಿ',
      login_submit: 'ಲಾಗಿನ್ ಮಾಡಿ',
      login_welcome: 'ಪ್ರಿಸಿಷನ್ ಪಾಂಡ್ ಇಂಟೆಲಿಜೆನ್ಸ್',
      login_tagline: 'ನಿರಂತರ ನೀರಿನ ಗುಣಮಟ್ಟದ ಟೆಲಿಮೆಟ್ರಿ, ಸ್ವಯಂಚಾಲಿತ ಸೆನ್ಸಾರ್ ತಪಾಸಣೆ ಮತ್ತು ಮುಂಗಡ ಆಮ್ಲಜನಕ ಎಚ್ಚರಿಕೆಗಳು — ಪ್ರತಿ ಬೆಳೆಗೆ ದಿನದ 24 ಗಂಟೆಗಳ ರಕ್ಷಣೆ.',
      role_farmer: 'ರೈತ',
      role_technician: 'ತಂತ್ರಜ್ಞ',
      role_admin: 'ನಿರ್ವಾಹಕ',
      nav_dashboard: 'ಡ್ಯಾಶ್‌ಬೋರ್ಡ್',
      nav_analytics: 'ವಿಶ್ಲೇಷಣೆ ಮತ್ತು ಕ್ರಮ',
      nav_recommendations: 'AI ಸಲಹೆಗಳು',
      nav_pond_doctor: 'ಪಾಂಡ್ ಡಾಕ್ಟರ್',
      nav_alerts: 'ಎಚ್ಚರಿಕೆಗಳು',
      nav_settings: 'ಸೆಟ್ಟಿಂಗ್‌ಗಳು',
      nav_profile: 'ಪ್ರೊಫೈಲ್',
      nav_requirements: 'ಅಗತ್ಯಗಳು (R1-R2)',
      nav_r4_security: 'ಭದ್ರತೆ ಮತ್ತು ಆಡಿಟ್',
      nav_logout: 'ಲಾಗ್ ಔಟ್',
      welcome_farmer: 'ಸ್ವಾಗತ, ರೈತ ಮಿತ್ರರೇ!',
      welcome_farmer_sub: 'ಕೆರೆಯ ನೇರ ಸ್ಥಿತಿ, ಸುರಕ್ಷತೆ ಮತ್ತು ತಕ್ಷಣದ ಕ್ರಮಗಳು',
      welcome_tech: 'ತಂತ್ರಜ್ಞ ಕ್ಷೇತ್ರ ಕನ್ಸೋಲ್',
      welcome_tech_sub: 'ಸೆನ್ಸಾರ್ ವಿಶ್ವಾಸಾರ್ಹತೆ (R2) ಮತ್ತು ಪರಿಶೀಲನೆ',
      welcome_admin: 'ಫಾರ್ಮ್ ಆಡಳಿತ ಭದ್ರತಾ ಕನ್ಸೋಲ್',
      welcome_admin_sub: 'ಸುರಕ್ಷಿತ ಮಿತಿಗಳು, RBAC ಮತ್ತು ಆಡಿಟ್ ಲಾಗ್',
      btn_tour: 'ಮಾರ್ಗದರ್ಶಿ',
      btn_auto_speak: 'ಸ್ವಯಂ ಧ್ವನಿ',
      siren_ready: 'ಸೈರನ್ ಸಿದ್ಧ',
      siren_armed: 'ಸೈರನ್ ಆನ್',
      btn_test_alarm: 'ಅಲಾರಾಂ ಪರೀಕ್ಷೆ',
      waiting_status: 'ಕಾಯುತ್ತಿದೆ',
      connected_status: 'ನೇರ',
      health_waiting_title: 'ನೇರ ಸೆನ್ಸಾರ್ ಮಾಹಿತಿಗಾಗಿ ಕಾಯುತ್ತಿದೆ',
      health_waiting_sub: 'ಸೆಟ್ಟಿಂಗ್‌ಗಳಲ್ಲಿ ESP32 USB ಅಥವಾ Wi-Fi ಮೂಲಕ ಸಂಪರ್ಕಿಸಿ.',
      lbl_temp: 'ಉಷ್ಣಾಂಶ',
      lbl_ph: 'pH ಮಟ್ಟ',
      lbl_salinity: 'ಲವಣಾಂಶ (TDS)',
      lbl_turbidity: 'ಮಣ್ಣಿನಾಂಶ (Turbidity)',
      lbl_do: 'ಕರಗಿದ ಆಮ್ಲಜನಕ (DO)',
      lbl_trends: 'ನೀರಿನ ಗುಣಮಟ್ಟದ ಪ್ರವೃತ್ತಿ',
      lbl_ai_sugg: 'AI ಸಲಹೆಗಳು',
      lbl_listen: 'ಆಲಿಸಿ',
      lbl_view_all: 'ಎಲ್ಲಾ ನೋಡಿ',
      lbl_rec_actions: 'ಶಿಫಾರಸು ಮಾಡಿದ ಕ್ರಮಗಳು',
      lbl_recent_alerts: 'ಇತ್ತೀಚಿನ ಎಚ್ಚರಿಕೆಗಳು',
      lbl_no_alerts: 'ಪ್ರಸ್ತುತ ಯಾವುದೇ ಎಚ್ಚರಿಕೆಗಳಿಲ್ಲ.',
      analytics_title: 'ವಿವರವಾದ ನೀರಿನ ಗುಣಮಟ್ಟ ವಿಶ್ಲೇಷಣೆ',
      btn_export_csv: 'CSV ಡೌನ್‌ಲೋಡ್',
      pd_title: 'ಪಾಂಡ್ ಡಾಕ್ಟರ್',
      pd_sub: 'AI ಮೂಲಕ ಮೀನಿನ ಆರೋಗ್ಯ ಪರೀಕ್ಷಿಸಿ',
      alerts_title: 'ಎಚ್ಚರಿಕೆಗಳ ಪಟ್ಟಿ ಮತ್ತು ಸೂಚನೆಗಳು',
      alerts_read_aloud: 'ಇತ್ತೀಚಿನ ಎಚ್ಚರಿಕೆಯನ್ನು ಕೇಳಿ',
      alerts_mark_read: 'ಎಲ್ಲಾ ಓದಿದಂತೆ ಗುರುತಿಸಿ',
      settings_title: 'ಕೆರೆ ಸೆಟ್ಟಿಂಗ್‌ಗಳು ಮತ್ತು ಮಿತಿಗಳು',
      profile_title: 'ರೈತರ ವಿವರಗಳು',
      req_title: 'ಮೌಲ್ಯಮಾಪನ ಅಗತ್ಯಗಳು',
      r4_title: 'ಫಾರ್ಮ್ ಡೇಟಾ ಭದ್ರತೆ ಮತ್ತು ಪ್ರವೇಶ ನಿಯಂತ್ರಣ',
      skip_to_main: 'ಮುಖ್ಯ ವಿಷಯಕ್ಕೆ ಹೋಗಿ',
    },
    ml: {
      login_title: 'സൈൻ ഇൻ ചെയ്യുക',
      login_hint: 'നിങ്ങളുടെ ഫാം വർക്ക്‌സ്‌പെയ്‌സ് തുറക്കാൻ റോൾ തിരഞ്ഞെടുക്കുക',
      login_submit: 'ലോഗിൻ ചെയ്യുക',
      login_welcome: 'പ്രിസിഷൻ പോണ്ട് ഇന്റലിജൻസ്',
      login_tagline: 'തുടർച്ചയായ ജലഗുണനിലവാര നിരീക്ഷണം, ഓട്ടോമേറ്റഡ് സെൻസർ പരിശോധന, മുൻകൂർ ഓക്സിജൻ മുന്നറിയിപ്പുകൾ — എല്ലാ വിളവെടുപ്പിനും 24 മണിക്കൂറും സുരക്ഷ.',
      role_farmer: 'കർഷകൻ',
      role_technician: 'ടെക്നീഷ്യൻ',
      role_admin: 'അഡ്മിൻ',
      nav_dashboard: 'ഡാഷ്ബോർഡ്',
      nav_analytics: 'വിശകലനവും നടപടിയും',
      nav_recommendations: 'AI നിർദ്ദേശങ്ങൾ',
      nav_pond_doctor: 'പോണ്ട് ഡോക്ടർ',
      nav_alerts: 'മുന്നറിയിപ്പുകൾ',
      nav_settings: 'സെറ്റിംഗുകൾ',
      nav_profile: 'പ്രൊഫൈൽ',
      nav_requirements: 'ആവശ്യങ്ങൾ (R1-R2)',
      nav_r4_security: 'സുരക്ഷ & ഓഡിറ്റ്',
      nav_logout: 'ലോഗ് ഔട്ട്',
      welcome_farmer: 'സ്വാഗതം, കർഷക സുഹൃത്തേ!',
      welcome_farmer_sub: 'കുളത്തിലെ തത്സമയ അവസ്ഥ, സുരക്ഷ, വേഗത്തിലുള്ള നടപടികൾ',
      btn_tour: 'വഴികാട്ടി',
      btn_auto_speak: 'ഓട്ടോ വോയിസ്',
      siren_ready: 'സൈറൺ തയ്യാർ',
      siren_armed: 'സൈറൺ ഓൺ',
      btn_test_alarm: 'ടെസ്റ്റ് അലാം',
      waiting_status: 'കാത്തിരിക്കുന്നു',
      connected_status: 'ലൈവ്',
      health_waiting_title: 'തത്സമയ സെൻസർ ഡാറ്റയ്ക്കായി കാത്തിരിക്കുന്നു',
      health_waiting_sub: 'സെറ്റിംഗുകളിൽ ESP32 USB അല്ലെങ്കിൽ Wi-Fi വഴി ബന്ധിപ്പിക്കുക.',
      lbl_temp: 'താപനില',
      lbl_ph: 'pH നില',
      lbl_salinity: 'ലവണത്വം (TDS)',
      lbl_turbidity: 'കലക്കൽ (Turbidity)',
      lbl_do: 'ഓക്സിജൻ (DO)',
      lbl_trends: 'ജലഗുണനിലവാര മാറ്റങ്ങൾ',
      lbl_ai_sugg: 'AI നിർദ്ദേശങ്ങൾ',
      lbl_listen: 'കേൾക്കുക',
      lbl_view_all: 'എല്ലാം കാണുക',
      lbl_rec_actions: 'നിർദ്ദേശിച്ച നടപടികൾ',
      lbl_recent_alerts: 'പുതിയ മുന്നറിയിപ്പുകൾ',
      lbl_no_alerts: 'നിലവിൽ മുന്നറിയിപ്പുകൾ ഒന്നുമില്ല.',
      analytics_title: 'വിശദമായ ജലഗുണനിലവാര വിശകലനം',
      btn_export_csv: 'CSV ഡൗൺലോഡ്',
      pd_title: 'പോണ്ട് ഡോക്ടർ',
      alerts_title: 'മുന്നറിയിപ്പ് ലോഗ്',
      alerts_read_aloud: 'പുതിയ മുന്നറിയിപ്പ് കേൾക്കുക',
      alerts_mark_read: 'എല്ലാം വായിച്ചതായി അടയാളപ്പെടുത്തുക',
      settings_title: 'കുളം സെറ്റിംഗുകളും പരിധികളും',
      skip_to_main: 'പ്രധാന ഉള്ളടക്കത്തിലേക്ക് പോകുക',
    },
    bn: {
      login_title: 'সাইন ইন করুন',
      login_hint: 'আপনার ফার্ম ওয়ার্কস্পেসে প্রবেশ করতে ভূমিকা নির্বাচন করুন',
      login_submit: 'লগইন করুন',
      login_welcome: 'প্রিসিশন পন্ড ইন্টেলিজেন্স',
      login_tagline: 'নিরবচ্ছিন্ন জলের মান টেলিমেট্রি, স্বয়ংক্রিয় সেন্সর ডায়াগনস্টিকস এবং আগাম অক্সিজেন সতর্কতা — প্রতিটি ফসলের সার্বক্ষণিক সুরক্ষা।',
      role_farmer: 'চাষী',
      role_technician: 'টেকনিশিয়ান',
      role_admin: 'অ্যাডমিন',
      nav_dashboard: 'ড্যাশবোর্ড',
      nav_analytics: 'বিশ্লেষণ ও পদক্ষেপ',
      nav_recommendations: 'AI পরামর্শ',
      nav_pond_doctor: 'পন্ড ডক্টর',
      nav_alerts: 'সতর্কতা',
      nav_settings: 'সেটিংস',
      nav_profile: 'প্রোফাইল',
      nav_requirements: 'প্রয়োজনীয়তা (R1-R2)',
      nav_r4_security: 'সুরক্ষা ও অডিট',
      nav_logout: 'লগ আউট',
      welcome_farmer: 'স্বাগতম, চাষী ভাই!',
      welcome_farmer_sub: 'পুকুরের লাইভ অবস্থা, সুরক্ষা এবং দ্রুত পদক্ষেপ',
      btn_tour: 'গাইড',
      btn_auto_speak: 'অটো ভয়েস',
      siren_ready: 'সাইরেন প্রস্তুত',
      siren_armed: 'সাইরেন চালু',
      btn_test_alarm: 'টেস্ট অ্যালার্ম',
      waiting_status: 'অপেক্ষমান',
      connected_status: 'লাইভ',
      health_waiting_title: 'লাইভ সেন্সর ডেটার জন্য অপেক্ষা করছে',
      health_waiting_sub: 'সেটিংসে ESP32 USB বা Wi-Fi সংযুক্ত করুন।',
      lbl_temp: 'তাপমাত্রা',
      lbl_ph: 'pH মাত্রা',
      lbl_salinity: 'লবণাক্ততা (TDS)',
      lbl_turbidity: 'ঘোলাভাব (Turbidity)',
      lbl_do: 'দ্রবীভূত অক্সিজেন (DO)',
      lbl_trends: 'জলের মানের ধারা',
      lbl_ai_sugg: 'AI পরামর্শ',
      lbl_listen: 'শুনুন',
      lbl_view_all: 'সব দেখুন',
      lbl_rec_actions: 'প্রস্তাবিত পদক্ষেপ',
      lbl_recent_alerts: 'সাম্প্রতিক সতর্কতা',
      lbl_no_alerts: 'এই মুহূর্তে কোনো সতর্কতা নেই।',
      analytics_title: 'বিস্তারিত জলের মান বিশ্লেষণ',
      btn_export_csv: 'CSV ডাউনলোড',
      pd_title: 'পন্ড ডক্টর',
      alerts_title: 'সতর্কতা লগ ও বিজ্ঞপ্তি',
      alerts_read_aloud: 'সর্বশেষ সতর্কতা শুনুন',
      alerts_mark_read: 'সব পঠিত হিসেবে চিহ্নিত করুন',
      settings_title: 'পুকুর সেটিংস ও নিরাপদ সীমা',
      skip_to_main: 'মূল অংশে যান',
    },
    or: {
      login_title: 'ସାଇନ୍ ଇନ୍ କରନ୍ତୁ',
      login_submit: 'ଲଗଇନ୍',
      nav_dashboard: 'ଡ୍ୟାଶବୋର୍ଡ',
      nav_analytics: 'ବିଶ୍ଳେଷଣ',
      nav_recommendations: 'AI ପରାମର୍ଶ',
      nav_pond_doctor: 'ପଣ୍ଡ ଡକ୍ଟର',
      nav_alerts: 'ସତର୍କତା',
      nav_settings: 'ସେଟିଂସ୍',
      welcome_farmer: 'ସ୍ୱାଗତ, ଚାଷୀ ଭାଇ!',
      lbl_temp: 'ତାପମାତ୍ରା',
      lbl_ph: 'pH ସ୍ତର',
      lbl_salinity: 'ଲବଣାକ୍ତତା',
      lbl_turbidity: 'ଅସ୍ୱଚ୍ଛତା',
      lbl_do: 'ଅମ୍ଳଜାନ (DO)',
      lbl_listen: 'ଶୁଣନ୍ତୁ',
      alerts_read_aloud: 'ସଦ୍ୟତମ ସତର୍କତା ଶୁଣନ୍ତୁ',
    },
  };

  const DYNAMIC_PHRASES = {
    te: [
      ['All Systems Balanced & Healthy', 'అన్ని వ్యవస్థలు సురక్షితంగా మరియు ఆరోగ్యంగా ఉన్నాయి'],
      ['Balanced & Productive', 'సమతుల్యంగా & ఆరోగ్యంగా ఉంది'],
      ['Low Dissolved Oxygen Crisis', 'తక్కువ ఆక్సిజన్ (DO) అత్యవసర పరిస్థితి'],
      ['Critical Pond Crisis', 'తీవ్రమైన చెరువు సమస్య'],
      ['Sensor Reliability Fault', 'సెన్సార్ లోపం గుర్తించబడింది'],
      ['Optimal', 'సురక్షితం'],
      ['Warning', 'హెచ్చరిక'],
      ['Critical', 'ప్రమాదకరం'],
      ['Ideal Range:', 'సురక్షిత పరిధి:'],
      ['No alerts at the moment.', 'ప్రస్తుతం ఎలాంటి హెచ్చరికలు లేవు.'],
      ['Waiting for Live Sensor Data', 'లైవ్ సెన్సార్ డేటా కోసం వేచి ఉంది'],
      ['Waiting for Live Sensor Input', 'లైవ్ సెన్సార్ ఇన్‌పుట్ కోసం వేచి ఉంది'],
      ['Switch ON all paddlewheel aerators immediately', 'వెంటనే అన్ని పాడిల్‌వీల్ ఏరేటర్లను ఆన్ చేయండి'],
    ],
    hi: [
      ['All Systems Balanced & Healthy', 'सभी प्रणालियाँ सुरक्षित और स्वस्थ हैं'],
      ['Balanced & Productive', 'संतुलित और स्वस्थ'],
      ['Low Dissolved Oxygen Crisis', 'कम ऑक्सीजन (DO) संकट'],
      ['Critical Pond Crisis', 'गंभीर तालाब संकट'],
      ['Sensor Reliability Fault', 'सेंसर में खराबी'],
      ['Optimal', 'सुरक्षित'],
      ['Warning', 'चेतावनी'],
      ['Critical', 'गंभीर'],
      ['Ideal Range:', 'आदर्श सीमा:'],
      ['No alerts at the moment.', 'फ़िलहाल कोई अलर्ट नहीं है।'],
      ['Waiting for Live Sensor Data', 'लाइव सेंसर डेटा की प्रतीक्षा है'],
      ['Waiting for Live Sensor Input', 'लाइव सेंसर इनपुट की प्रतीक्षा है'],
      ['Switch ON all paddlewheel aerators immediately', 'तुरंत सभी पैडलव्हील एरेटर चालू करें'],
    ],
    ta: [
      ['All Systems Balanced & Healthy', 'அனைத்து அமைப்புகளும் பாதுகாப்பாகவும் ஆரோக்கியமாகவும் உள்ளன'],
      ['Balanced & Productive', 'சமநிலையானது & ஆரோக்கியமானது'],
      ['Low Dissolved Oxygen Crisis', 'குறைந்த ஆக்ஸிஜன் (DO) நெருக்கடி'],
      ['Critical Pond Crisis', 'அவசர குளம் பிரச்சனை'],
      ['Sensor Reliability Fault', 'சென்சார் பழுது கண்டறியப்பட்டது'],
      ['Optimal', 'பாதுகாப்பு'],
      ['Warning', 'எச்சரிக்கை'],
      ['Critical', 'அவசரம்'],
      ['Ideal Range:', 'பாதுகாப்பான வரம்பு:'],
      ['No alerts at the moment.', 'தற்போது எச்சரிக்கைகள் எதுவுமில்லை.'],
      ['Waiting for Live Sensor Data', 'நேரடி சென்சார் தகவலுக்காக காத்திருக்கிறது'],
      ['Waiting for Live Sensor Input', 'நேரடி சென்சார் தகவலுக்காக காத்திருக்கிறது'],
    ],
    kn: [
      ['All Systems Balanced & Healthy', 'ಎಲ್ಲಾ ವ್ಯವಸ್ಥೆಗಳು ಸುರಕ್ಷಿತ ಮತ್ತು ಆರೋಗ್ಯಕರವಾಗಿವೆ'],
      ['Balanced & Productive', 'ಸಮತೋಲಿತ ಮತ್ತು ಆರೋಗ್ಯಕರ'],
      ['Low Dissolved Oxygen Crisis', 'ಕಡಿಮೆ ಆಮ್ಲಜನಕ (DO) ತುರ್ತು ಸ್ಥಿತಿ'],
      ['Critical Pond Crisis', 'ತೀವ್ರ ಕೆರೆ ಸಮಸ್ಯೆ'],
      ['Sensor Reliability Fault', 'ಸೆನ್ಸಾರ್ ದೋಷ ಪತ್ತೆಯಾಗಿದೆ'],
      ['Optimal', 'ಸುರಕ್ಷಿತ'],
      ['Warning', 'ಎಚ್ಚರಿಕೆ'],
      ['Critical', 'ಅಪಾಯಕಾರಿ'],
      ['Ideal Range:', 'ಸುರಕ್ಷಿತ ಮಿತಿ:'],
      ['No alerts at the moment.', 'ಪ್ರಸ್ತುತ ಯಾವುದೇ ಎಚ್ಚರಿಕೆಗಳಿಲ್ಲ.'],
      ['Waiting for Live Sensor Data', 'ನೇರ ಸೆನ್ಸಾರ್ ಮಾಹಿತಿಗಾಗಿ ಕಾಯುತ್ತಿದೆ'],
      ['Waiting for Live Sensor Input', 'ನೇರ ಸೆನ್ಸಾರ್ ಮಾಹಿತಿಗಾಗಿ ಕಾಯುತ್ತಿದೆ'],
    ],
    ml: [
      ['All Systems Balanced & Healthy', 'എല്ലാ സംവിധാനങ്ങളും സുരക്ഷിതവും ആരോഗ്യകരവുമാണ്'],
      ['Optimal', 'സുരക്ഷിതം'],
      ['Warning', 'മുന്നറിയിപ്പ്'],
      ['Critical', 'അടിയന്തരം'],
      ['Ideal Range:', 'സുരക്ഷിത പരിധി:'],
      ['No alerts at the moment.', 'നിലവിൽ മുന്നറിയിപ്പുകൾ ഒന്നുമില്ല.'],
    ],
    bn: [
      ['All Systems Balanced & Healthy', 'সব ব্যবস্থা নিরাপদ ও সুস্থ আছে'],
      ['Optimal', 'নিরাপদ'],
      ['Warning', 'সতর্কতা'],
      ['Critical', 'জরুরি'],
      ['Ideal Range:', 'নিরাপদ সীমা:'],
      ['No alerts at the moment.', 'এই মুহূর্তে কোনো সতর্কতা নেই।'],
    ],
  };

  const ONBOARDING_STEPS = {
    en: [
      {
        badge: 'STEP 1 OF 4 • LANGUAGE & HD VOICE',
        title: 'Use PondProof in South Indian, Bengali, Hindi, or English',
        body: 'Pick your preferred language in Settings or here. Tap Listen or enable Auto Voice for crisp Google/Neural HD spoken briefings.',
        tip: 'Tip: Supports English, Telugu, Hindi, Tamil, Kannada, Malayalam, Bengali & Odia.',
      },
      {
        badge: 'STEP 2 OF 4 • LIVE POND SENSORS',
        title: 'Check All 5 Water Parameters Side by Side',
        body: 'Monitor Dissolved Oxygen, Temperature, pH, Salinity, and Turbidity in real time across your live pond and comparison pond.',
        tip: 'Green means safe; Yellow or Red warns you within 60 seconds.',
      },
      {
        badge: 'STEP 3 OF 4 • SENSOR FAULT VS POND CRISIS',
        title: 'Know If the Probe Is Broken or the Pond Is in Danger',
        body: 'Trust Gate separates stuck, drifting, or spiking sensors from real oxygen crashes and predicts nighttime DO drops 1–2 hours ahead.',
        tip: 'No wasted electricity or false panic from faulty wiring.',
      },
      {
        badge: 'STEP 4 OF 4 • GUIDED RECOVERY & SIREN',
        title: 'Follow 4-Step Actions & Capture +30m Recovery',
        body: 'Open Analytics for your guided aerator, feeding & water-exchange checklist, log +30m follow-ups, and export Weekly PDF Reports.',
        tip: 'You can replay this tour anytime from Settings → Guide.',
      },
    ],
    te: [
      {
        badge: 'దశ 1 / 4 • భాష & HD వాయిస్',
        title: 'తెలుగు, తమిళం, కన్నడ, హిందీ లేదా ఇంగ్లీషులో ఉపయోగించండి',
        body: 'సెట్టింగులలో మీ భాషను ఎంచుకోండి. ప్రతి హెచ్చరికను స్పష్టమైన వాయిస్‌లో వినడానికి "వినండి" లేదా "ఆటో వాయిస్" ఆన్ చేయండి.',
        tip: 'చిట్కా: తెలుగు వాయిస్ అలర్ట్ వినడానికి తెలుగు ఎంచుకోండి.',
      },
      {
        badge: 'దశ 2 / 4 • లైవ్ చెరువు సెన్సార్లు',
        title: '5 నీటి నాణ్యత విలువలను ఒకేసారి చూడండి',
        body: 'కరిగిన ఆక్సిజన్ (DO), ఉష్ణోగ్రత, pH, లవణీయత మరియు టర్బిడిటీ విలువలను ప్రత్యక్షంగా గమనించండి.',
        tip: 'ఆకుపచ్చ రంగు సురక్షితం; పసుపు లేదా ఎరుపు రంగు తక్షణ హెచ్చరికను ఇస్తుంది.',
      },
      {
        badge: 'దశ 3 / 4 • సెన్సార్ లోపం vs చెరువు సమస్య',
        title: 'ప్రోబ్ పాడైందా లేదా చెరువు ప్రమాదంలో ఉందా తెలుసుకోండి',
        body: 'సెన్సార్ వైర్ లోపాలను (Stuck/Drift/Spike) నిజమైన ఆక్సిజన్ పతనం నుండి AI వేరు చేస్తుంది మరియు 1–2 గంటల ముందే హెచ్చరిస్తుంది.',
        tip: 'తప్పుడు అలారాల వల్ల సమయం మరియు విద్యుత్ వృథా కాదు.',
      },
      {
        badge: 'దశ 4 / 4 • మార్గదర్శక చర్యలు & సైరన్',
        title: '4 దశల చర్యలు & +30ని రికవరీ నమోదు చేయండి',
        body: 'ఏరేటర్, మేత మరియు నీటి మార్పిడి చెక్‌లిస్ట్‌ను పూర్తి చేసి, 30 నిమిషాల తర్వాత విలువను సేవ్ చేయండి మరియు వీక్లీ PDF పొందండి.',
        tip: 'సెట్టింగులలో "గైడ్" బటన్ నొక్కి ఎప్పుడైనా మళ్లీ చూడవచ్చు.',
      },
    ],
    hi: [
      {
        badge: 'चरण 1 / 4 • भाषा और HD आवाज़',
        title: 'तेलुगु, तमिल, कन्नड़, बंगाली, हिंदी या अंग्रेज़ी में उपयोग करें',
        body: 'सेटिंग्स में अपनी भाषा चुनें। हर अलर्ट को साफ़ आवाज़ में सुनने के लिए "सुनें" या "ऑटो आवाज़" चालू करें।',
        tip: 'सुझाव: साफ़ हिंदी आवाज़ सुनने के लिए हिन्दी चुनें।',
      },
      {
        badge: 'चरण 2 / 4 • लाइव तालाब सेंसर',
        title: 'सभी 5 जल पैरामीटर एक साथ देखें',
        body: 'घुलित ऑक्सीजन (DO), तापमान, pH, लवणता और गंदलापन को रीयल टाइम में मॉनिटर करें।',
        tip: 'हरा रंग सुरक्षित है; पीला या लाल रंग 60 सेकंड में चेतावनी देता है।',
      },
      {
        badge: 'चरण 3 / 4 • सेंसर खराबी बनाम तालाब संकट',
        title: 'जानें कि सेंसर खराब है या तालाब खतरे में है',
        body: 'AI खराब सेंसर (Stuck/Drift/Spike) को असली ऑक्सीजन संकट से अलग करता है और 1–2 घंटे पहले ही रात के DO ड्रॉप की चेतावनी देता है।',
        tip: 'झूठे अलार्म से बिजली और समय बर्बाद नहीं होता।',
      },
      {
        badge: 'चरण 4 / 4 • गाइडेड रिकवरी और सायरन',
        title: '4-चरण की कार्रवाई करें और +30m जांच दर्ज करें',
        body: 'एरेटर, चारा और पानी बदलने की चेकलिस्ट पूरी करें, 30 मिनट बाद रीडिंग सेव करें और साप्ताहिक PDF रिपोर्ट डाउनलोड करें।',
        tip: 'सेटिंग्स में "गाइड" बटन दबाकर कभी भी दोबारा देख सकते हैं।',
      },
    ],
    ta: [
      {
        badge: 'படி 1 / 4 • மொழி & தெளிவான குரல்',
        title: 'தமிழ், தெலுங்கு, கன்னடம், இந்தி அல்லது ஆங்கிலத்தில் பயன்படுத்துங்கள்',
        body: 'அமைப்புகளில் உங்கள் மொழியைத் தேர்ந்தெடுத்து தெளிவான குரல் வழிகாட்டுதலை கேளுங்கள்.',
        tip: 'குறிப்பு: தமிழ் குரல் எச்சரிக்கையை கேட்க தமிழ் தேர்வு செய்யவும்.',
      },
      {
        badge: 'படி 2 / 4 • நேரடி குள சென்சார்கள்',
        title: '5 நீர் அளவுருக்களையும் உடனுக்குடன் பாருங்கள்',
        body: 'ஆக்ஸிஜன் (DO), வெப்பநிலை, pH, உப்புத்தன்மை மற்றும் கலங்கல் தன்மையை நேரடியாக கண்காணிக்கவும்.',
        tip: 'பச்சை என்றால் பாதுகாப்பானது; சிவப்பு என்றால் உடனடி நடவடிக்கை தேவை.',
      },
      {
        badge: 'படி 3 / 4 • சென்சார் பழுது vs குளம் அபாயம்',
        title: 'சென்சார் பழுதா அல்லது உண்மையான குள பிரச்சனையா என அறியவும்',
        body: 'பழுதடைந்த சென்சார் எச்சரிக்கைகளை உண்மையான ஆக்ஸிஜன் குறைவிலிருந்து AI பிரித்தறியும்.',
        tip: 'தவறான அலாரங்களால் மின்சாரம் வீணாகாது.',
      },
      {
        badge: 'படி 4 / 4 • மீட்பு நடவடிக்கைகள்',
        title: '4-படி செயல்கள் & +30 நிமிட சோதனை',
        body: 'ஏரேட்டர் மற்றும் தீவன நடவடிக்கைகளை பதிவு செய்து வாராந்திர PDF அறிக்கையை பதிவிறக்கவும்.',
        tip: 'அமைப்புகளில் உள்ள வழிகாட்டியை எப்போது வேண்டுமானாலும் பார்க்கலாம்.',
      },
    ],
    kn: [
      {
        badge: 'ಹಂತ 1 / 4 • ಭಾಷೆ ಮತ್ತು ಸ್ಪಷ್ಟ ಧ್ವನಿ',
        title: 'ಕನ್ನಡ, ತೆಲುಗು, ತಮಿಳು, ಹಿಂದಿ ಅಥವಾ ಇಂಗ್ಲಿಷ್‌ನಲ್ಲಿ ಬಳಸಿ',
        body: 'ಸೆಟ್ಟಿಂಗ್‌ಗಳಲ್ಲಿ ನಿಮ್ಮ ಭಾಷೆಯನ್ನು ಆಯ್ಕೆ ಮಾಡಿ ಮತ್ತು ಸ್ಪಷ್ಟ ಧ್ವನಿಯಲ್ಲಿ ಎಚ್ಚರಿಕೆಗಳನ್ನು ಆಲಿಸಿ.',
        tip: 'ಸಲಹೆ: ಕನ್ನಡ ಧ್ವನಿ ಎಚ್ಚರಿಕೆಗಾಗಿ ಕನ್ನಡ ಆಯ್ಕೆ ಮಾಡಿ.',
      },
      {
        badge: 'ಹಂತ 2 / 4 • ನೇರ ಕೆರೆ ಸೆನ್ಸಾರ್‌ಗಳು',
        title: 'ಎಲ್ಲಾ 5 ನೀರಿನ ಗುಣಮಟ್ಟಗಳನ್ನು ಒಟ್ಟಿಗೆ ನೋಡಿ',
        body: 'ಆಮ್ಲಜನಕ (DO), ಉಷ್ಣಾಂಶ, pH, ಲವಣಾಂಶ ಮತ್ತು ಮಣ್ಣಿನಾಂಶವನ್ನು ನೇರವಾಗಿ ಗಮನಿಸಿ.',
        tip: 'ಹಸಿರು ಸುರಕ್ಷಿತವಾಗಿದೆ; ಕೆಂಪು ತಕ್ಷಣದ ಎಚ್ಚರಿಕೆಯನ್ನು ನೀಡುತ್ತದೆ.',
      },
      {
        badge: 'ಹಂತ 3 / 4 • ಸೆನ್ಸಾರ್ ದೋಷ vs ಕೆರೆ ಅಪಾಯ',
        title: 'ಸೆನ್ಸಾರ್ ಕೆಟ್ಟಿದೆಯೇ ಅಥವಾ ಕೆರೆ ಅಪಾಯದಲ್ಲಿದೆಯೇ ತಿಳಿಯಿರಿ',
        body: 'AI ಸೆನ್ಸಾರ್ ದೋಷಗಳನ್ನು ನಿಜವಾದ ಆಮ್ಲಜನಕ ಕುಸಿತದಿಂದ ಪ್ರತ್ಯೇಕಿಸುತ್ತದೆ.',
        tip: 'ಸುಳ್ಳು ಅಲಾರಂಗಳಿಂದ ವಿದ್ಯುತ್ ವ್ಯರ್ಥವಾಗುವುದಿಲ್ಲ.',
      },
      {
        badge: 'ಹಂತ 4 / 4 • ಮಾರ್ಗದರ್ಶಿ ಕ್ರಮಗಳು',
        title: '4-ಹಂತದ ಕ್ರಮಗಳು ಮತ್ತು +30ನಿ ವರದಿ',
        body: 'ಏರೇಟರ್ ಮತ್ತು ಆಹಾರ ಕ್ರಮಗಳನ್ನು ಪೂರ್ಣಗೊಳಿಸಿ ಸಾಪ್ತಾಹಿಕ PDF ವರದಿಯನ್ನು ಪಡೆಯಿರಿ.',
        tip: 'ಸೆಟ್ಟಿಂಗ್‌ಗಳಿಂದ ಈ ಮಾರ್ಗದರ್ಶಿಯನ್ನು ಯಾವಾಗ ಬೇಕಾದರೂ ನೋಡಬಹುದು.',
      },
    ],
  };

  let currentUiLang = localStorage.getItem(UI_LANG_KEY) || 'en';
  if (!SUPPORTED_LANGS.includes(currentUiLang)) currentUiLang = 'en';
  let autoSpeakEnabled = localStorage.getItem(AUTO_SPEAK_KEY) === 'true';
  let onboardingIdx = 0;
  let lastAutoSpokenKey = '';
  let activeVoiceAudio = null;
  let activeAudioUrl = null;
  let voicePlaySeq = 0;

  function getLang() {
    return currentUiLang;
  }

  function t(key, lang) {
    const l = lang || currentUiLang;
    return (TRANSLATIONS[l] && TRANSLATIONS[l][key]) || TRANSLATIONS.en[key] || key;
  }

  function translateTextNodes(lang) {
    const dict = TRANSLATIONS[lang] || TRANSLATIONS.en;

    document.querySelectorAll('[data-i18n]').forEach((el) => {
      const k = el.getAttribute('data-i18n');
      if (k && dict[k]) el.textContent = dict[k];
    });

    const setText = (sel, key) => {
      const el = document.querySelector(sel);
      const val = dict[key] || TRANSLATIONS.en[key];
      if (el && val) el.textContent = val;
    };
    setText('#pondLoginForm h1', 'login_title');
    setText('.pp-login-hint', 'login_hint');
    setText('#loginSubmitBtn', 'login_submit');
    setText('.pp-login-overlay-content h2', 'login_welcome');
    setText('.pp-login-overlay-content p', 'login_tagline');
    setText('#loginPresetFarmer span:last-child', 'role_farmer');
    setText('#loginPresetTech span:last-child', 'role_technician');
    setText('#loginPresetAdmin span:last-child', 'role_admin');

    setText('.nav-item-btn[data-nav="Dashboard"] .nav-item-left span', 'nav_dashboard');
    setText('.nav-item-btn[data-nav="Analytics"] .nav-item-left span', 'nav_analytics');
    setText('.nav-item-btn[data-nav="Recommendations"] .nav-item-left span', 'nav_recommendations');
    setText('.nav-item-btn[data-nav="Pond-Doctor"] .nav-item-left span', 'nav_pond_doctor');
    setText('.nav-item-btn[data-nav="Alerts"] .nav-item-left span', 'nav_alerts');
    setText('.nav-item-btn[data-nav="Settings"] .nav-item-left span', 'nav_settings');
    setText('.nav-item-btn[data-nav="Profile"] .nav-item-left span', 'nav_profile');
    setText('.nav-item-btn[data-nav="Requirements"] .nav-item-left span', 'nav_requirements');
    setText('.nav-item-btn[data-nav="R4-Security"] .nav-item-left span', 'nav_r4_security');
    setText('#logoutNavBtn .nav-item-left span', 'nav_logout');
    setText('.skip-to-content', 'skip_to_main');
    setText('#replayOnboardingLabel', 'btn_tour');
    setText('#r5AutoSpeakLabel', 'btn_auto_speak');
    setText('#emergencyTestBtn', 'btn_test_alarm');
    setText('#speakLatestAlertLabel', 'alerts_read_aloud');
    setText('#ackAllAlertsBtn', 'alerts_mark_read');
    setText('#exportCsvBtn', 'btn_export_csv');
    setText('.trends-card .panel-title', 'lbl_trends');
    setText('.ai-card .panel-title', 'lbl_ai_sugg');
    setText('.pro-tips-title', 'lbl_rec_actions');
    setText('.alerts-card .panel-title', 'lbl_recent_alerts');
    setText('#view-analytics .analytics-card h2', 'analytics_title');
    setText('#view-pond-doctor .pd-hero h1', 'pd_title');
    setText('#view-pond-doctor .pd-hero p', 'pd_sub');
    setText('#view-alerts .panel-title', 'alerts_title');
    setText('#view-r4-security .r4-sec-title', 'r4_title');

    const sensorLabels = document.querySelectorAll('#view-dashboard .sensor-card .sensor-label');
    const sensorKeys = ['lbl_temp', 'lbl_ph', 'lbl_salinity', 'lbl_turbidity', 'lbl_do'];
    sensorLabels.forEach((lbl, idx) => {
      const k = sensorKeys[idx];
      const val = (k && (dict[k] || TRANSLATIONS.en[k])) || '';
      if (!val) return;
      const badge = lbl.querySelector('.soft-sensed-badge');
      lbl.textContent = val + ' ';
      if (badge) lbl.appendChild(badge);
    });

    const role = (document.body.dataset.pondRole || 'farmer').toLowerCase();
    if (role === 'admin') {
      setText('.welcome-title', 'welcome_admin');
      setText('.welcome-subtitle', 'welcome_admin_sub');
    } else if (role === 'technician') {
      setText('.welcome-title', 'welcome_tech');
      setText('.welcome-subtitle', 'welcome_tech_sub');
    } else {
      setText('.welcome-title', 'welcome_farmer');
      setText('.welcome-subtitle', 'welcome_farmer_sub');
    }
  }

  function translateDynamicStatusTexts(lang) {
    if (lang === 'en') return;
    const pairs = DYNAMIC_PHRASES[lang] || [];
    if (!pairs.length) return;
    const selectors = [
      '#healthBannerTitle',
      '#healthBannerSub',
      '#aiStatusTitle',
      '#aiStatusDesc',
      '#recentAlertTitle',
      '#view-dashboard .sensor-range-pill',
      '#view-dashboard .sensor-trend',
      '#proTipsList .pro-tip-item span:last-child',
    ];
    selectors.forEach((sel) => {
      document.querySelectorAll(sel).forEach((el) => {
        let txt = el.textContent || '';
        for (const [enTxt, trTxt] of pairs) {
          if (txt.includes(enTxt)) {
            txt = txt.split(enTxt).join(trTxt);
          }
        }
        el.textContent = txt;
      });
    });
  }

  function syncLanguageUI(lang) {
    document.documentElement.lang = lang;
    document.querySelectorAll('[data-global-lang]').forEach((btn) => {
      const active = btn.getAttribute('data-global-lang') === lang;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
    const cfgSel = document.getElementById('cfgVoiceLang');
    if (cfgSel && SUPPORTED_LANGS.includes(lang)) cfgSel.value = lang;
    const dashVoiceSel = document.getElementById('voiceLangSelect');
    if (dashVoiceSel && SUPPORTED_LANGS.includes(lang)) dashVoiceSel.value = lang;
    if (lang === 'te' || lang === 'en') {
      const r3LangBtn = document.querySelector(`#r3AnalyticsHub [data-r3-lang="${lang}"]`);
      if (r3LangBtn && typeof window.r3Lang !== 'undefined') {
        r3LangBtn.click();
      }
    }
    const pdfHref = `/api/requirements/r3/weekly-pdf?lang=${encodeURIComponent(lang)}`;
    const r3PdfBtn = document.getElementById('r3DownloadPdfBtn');
    if (r3PdfBtn) r3PdfBtn.setAttribute('href', pdfHref);
    const analyticsPdfBtn = document.getElementById('analyticsWeeklyPdfBtn');
    if (analyticsPdfBtn) analyticsPdfBtn.setAttribute('href', pdfHref);
  }

  function setGlobalLanguage(lang) {
    const clean = SUPPORTED_LANGS.includes(lang) ? lang : 'en';
    currentUiLang = clean;
    try {
      localStorage.setItem(UI_LANG_KEY, clean);
      localStorage.setItem('pondproof_voice_lang', clean);
    } catch {
      // Ignore storage failures
    }
    syncLanguageUI(clean);
    translateTextNodes(clean);
    translateDynamicStatusTexts(clean);
    renderOnboardingStep();
    // Quietly warm TTS audio cache in background for instant playback when user taps Listen
    try {
      fetch(`/api/voice-tts?prefetch=1&lang=${encodeURIComponent(clean)}`, { cache: 'no-store' }).catch(() => {});
    } catch {}
  }

  function stopAllVoice() {
    voicePlaySeq += 1;
    if (activeVoiceAudio) {
      try {
        activeVoiceAudio.pause();
        activeVoiceAudio.currentTime = 0;
      } catch {}
      activeVoiceAudio = null;
    }
    if (activeAudioUrl) {
      try { URL.revokeObjectURL(activeAudioUrl); } catch {}
      activeAudioUrl = null;
    }
    if ('speechSynthesis' in window) {
      try { window.speechSynthesis.cancel(); } catch {}
    }
  }

  function pickCrispBrowserVoice(voices, lang, bcp) {
    if (!voices || !voices.length) return null;
    const langLow = lang.toLowerCase();
    const bcpLow = bcp.toLowerCase();
    const matching = voices.filter((v) => {
      const vl = (v.lang || '').toLowerCase().replace('_', '-');
      return vl === bcpLow || vl.startsWith(langLow + '-') || vl === langLow;
    });
    const pool = matching.length ? matching : voices;
    return (
      pool.find((v) => /google/i.test(v.name) && (v.lang || '').toLowerCase().startsWith(langLow)) ||
      pool.find((v) => /(online.*natural|natural|neural)/i.test(v.name) && (v.lang || '').toLowerCase().startsWith(langLow)) ||
      pool.find((v) => (v.lang || '').toLowerCase().replace('_', '-') === bcpLow) ||
      matching[0] ||
      null
    );
  }

  function speakWithCrispBrowserSpeech(text, lang, bcp) {
    if (!('speechSynthesis' in window) || !text) return;
    try {
      window.speechSynthesis.cancel();
      const speakOnce = () => {
        const utter = new SpeechSynthesisUtterance(text);
        utter.lang = bcp;
        utter.rate = 0.96;
        utter.pitch = 1.0;
        const match = pickCrispBrowserVoice(window.speechSynthesis.getVoices(), lang, bcp);
        if (match) utter.voice = match;
        window.speechSynthesis.speak(utter);
      };
      if (window.speechSynthesis.getVoices().length === 0) {
        let fired = false;
        const onVoices = () => {
          if (fired) return;
          fired = true;
          speakOnce();
        };
        window.speechSynthesis.addEventListener('voiceschanged', onVoices, { once: true });
        setTimeout(onVoices, 250);
      } else {
        speakOnce();
      }
    } catch {
      // Caption remains visible
    }
  }

  async function speakTextInSelectedLang(text, overrideLang, directAudioUrl = '') {
    const lang = SUPPORTED_LANGS.includes(overrideLang) ? overrideLang : currentUiLang;
    const bcpMap = {
      en: 'en-IN',
      te: 'te-IN',
      hi: 'hi-IN',
      ta: 'ta-IN',
      kn: 'kn-IN',
      ml: 'ml-IN',
      bn: 'bn-IN',
      or: 'or-IN',
    };
    const bcp = bcpMap[lang] || 'en-IN';
    const captionEl = document.getElementById('r5SpeechCaption');
    if (captionEl && text) {
      captionEl.textContent = `[${bcp}] ${text}`;
    }
    if (!text && !directAudioUrl) return;

    stopAllVoice();
    const mySeq = voicePlaySeq;

    // 1) Primary: Instant cached/streaming Google + Neural HD MP3 audio
    try {
      const audioSrc =
        directAudioUrl ||
        `/api/voice-tts?lang=${encodeURIComponent(lang)}&text=${encodeURIComponent(text)}&t=${Date.now()}`;
      const audio = new Audio(audioSrc);
      activeVoiceAudio = audio;
      audio.onended = () => {
        if (activeVoiceAudio === audio) activeVoiceAudio = null;
      };
      await audio.play();
      if (mySeq !== voicePlaySeq) {
        try { audio.pause(); } catch {}
        return false;
      }
      return true;
    } catch {
      if (activeVoiceAudio) activeVoiceAudio = null;
      // Fall back cleanly to upgraded Google/Natural Web Speech voice below
    }

    if (mySeq !== voicePlaySeq || !text) return false;
    // 2) Offline Fallback: Prioritize Google / Online Natural browser voice
    speakWithCrispBrowserSpeech(text, lang, bcp);
    return false;
  }

  async function speakLiveBriefing() {
    const lang = currentUiLang;
    // Start audio directly via single HTTP request instead of waiting sequentially
    const directUrl = `/api/voice-tts?lang=${encodeURIComponent(lang)}&t=${Date.now()}`;
    const audioPromise = speakTextInSelectedLang('', lang, directUrl);
    try {
      const res = await fetch(`/api/voice-advisory?lang=${encodeURIComponent(lang)}`, { cache: 'no-store' });
      const data = await res.json();
      if (res.ok && data.ok && data.script) {
        if (typeof window.showPondNotification === 'function') {
          window.showPondNotification(`Voice (${data.language_name})`, data.script, 'info');
        }
        const mp3Played = await audioPromise;
        if (!mp3Played) {
          speakWithCrispBrowserSpeech(data.script, lang, data.speech_lang || 'en-IN');
        }
        return;
      }
    } catch {
      // Fallback below
    }
    await audioPromise;
  }

  function maybeAutoSpeakAlert(state) {
    if (!autoSpeakEnabled || !state) return;
    const em = state.emergency_alert || {};
    const an = (state.latest || {}).analysis || {};
    const risk = String(an.risk_level || '');
    if (!em.emergency_active && risk !== 'CRITICAL' && risk !== 'ELEVATED') return;
    const key = `${em.incident_id || 0}|${risk}|${currentUiLang}`;
    if (key === lastAutoSpokenKey) return;
    lastAutoSpokenKey = key;
    speakLiveBriefing();
  }

  function renderOnboardingStep() {
    const modal = document.getElementById('r5OnboardingModal');
    if (!modal) return;
    const steps = ONBOARDING_STEPS[currentUiLang] || ONBOARDING_STEPS.en;
    onboardingIdx = Math.max(0, Math.min(steps.length - 1, onboardingIdx));
    const st = steps[onboardingIdx];

    const badge = document.getElementById('r5OnboardBadge');
    const title = document.getElementById('r5OnboardTitle');
    const body = document.getElementById('r5OnboardBody');
    const tip = document.getElementById('r5OnboardTip');
    const dots = document.getElementById('r5OnboardDots');
    const prevBtn = document.getElementById('r5OnboardPrevBtn');
    const nextBtn = document.getElementById('r5OnboardNextBtn');

    if (badge) badge.textContent = st.badge;
    if (title) title.textContent = st.title;
    if (body) body.textContent = st.body;
    if (tip) tip.textContent = st.tip;
    if (dots) {
      dots.innerHTML = steps
        .map((_, idx) => `<span class="r5-dot ${idx === onboardingIdx ? 'is-active' : ''}"></span>`)
        .join('');
    }
    if (prevBtn) prevBtn.disabled = onboardingIdx === 0;
    if (nextBtn) {
      const doneLabels = {
        en: 'Finish & Start',
        te: 'ముగించి ప్రారంభించండి',
        hi: 'समाप्त करें और शुरू करें',
        ta: 'முடித்து தொடங்கு',
        kn: 'ಮುಗಿಸಿ ಪ್ರಾರಂಭಿಸಿ',
      };
      const nextLabels = {
        en: 'Next →',
        te: 'తదుపరి →',
        hi: 'अगला →',
        ta: 'அடுத்து →',
        kn: 'ಮುಂದೆ →',
      };
      nextBtn.textContent =
        onboardingIdx === steps.length - 1
          ? doneLabels[currentUiLang] || doneLabels.en
          : nextLabels[currentUiLang] || nextLabels.en;
    }
  }

  function openOnboardingTour(startAtZero = true) {
    const modal = document.getElementById('r5OnboardingModal');
    if (!modal) return;
    if (startAtZero) onboardingIdx = 0;
    renderOnboardingStep();
    modal.style.display = 'flex';
    modal.setAttribute('aria-hidden', 'false');
  }

  function closeOnboardingTour() {
    const modal = document.getElementById('r5OnboardingModal');
    if (!modal) return;
    modal.style.display = 'none';
    modal.setAttribute('aria-hidden', 'true');
    stopAllVoice();
    try {
      localStorage.setItem(ONBOARDING_DONE_KEY, '1');
    } catch {
      // Ignore
    }
  }

  function initR5AccessibilityAndI18n() {
    document.querySelectorAll('[data-global-lang]').forEach((btn) => {
      btn.addEventListener('click', () => setGlobalLanguage(btn.getAttribute('data-global-lang')));
    });

    document.getElementById('cfgVoiceLang')?.addEventListener('change', (e) => {
      setGlobalLanguage(e.target.value);
    });

    const autoBtn = document.getElementById('r5AutoSpeakToggle');
    if (autoBtn) {
      autoBtn.classList.toggle('is-active', autoSpeakEnabled);
      autoBtn.setAttribute('aria-pressed', autoSpeakEnabled ? 'true' : 'false');
      autoBtn.addEventListener('click', () => {
        autoSpeakEnabled = !autoSpeakEnabled;
        try { localStorage.setItem(AUTO_SPEAK_KEY, autoSpeakEnabled ? 'true' : 'false'); } catch {}
        autoBtn.classList.toggle('is-active', autoSpeakEnabled);
        autoBtn.setAttribute('aria-pressed', autoSpeakEnabled ? 'true' : 'false');
        if (autoSpeakEnabled) speakLiveBriefing();
      });
    }

    document.getElementById('speakLatestAlertBtn')?.addEventListener('click', speakLiveBriefing);
    document.getElementById('replayOnboardingBtn')?.addEventListener('click', () => openOnboardingTour(true));
    document.getElementById('r5OnboardCloseBtn')?.addEventListener('click', closeOnboardingTour);
    document.getElementById('r5OnboardPrevBtn')?.addEventListener('click', () => {
      onboardingIdx = Math.max(0, onboardingIdx - 1);
      renderOnboardingStep();
    });
    document.getElementById('r5OnboardNextBtn')?.addEventListener('click', () => {
      const total = (ONBOARDING_STEPS[currentUiLang] || ONBOARDING_STEPS.en).length;
      if (onboardingIdx >= total - 1) {
        closeOnboardingTour();
      } else {
        onboardingIdx += 1;
        renderOnboardingStep();
      }
    });
    document.getElementById('r5OnboardSpeakBtn')?.addEventListener('click', () => {
      const steps = ONBOARDING_STEPS[currentUiLang] || ONBOARDING_STEPS.en;
      const st = steps[onboardingIdx];
      speakTextInSelectedLang(`${st.title}. ${st.body}`, currentUiLang);
    });

    setGlobalLanguage(currentUiLang);

    const isEmbed = new URLSearchParams(window.location.search).get('embed') === 'android';
    if (!isEmbed && !localStorage.getItem(ONBOARDING_DONE_KEY)) {
      const gate = document.getElementById('pondLoginGate');
      if (gate && gate.classList.contains('is-hidden')) {
        openOnboardingTour(true);
      }
    }
  }

  window.PondVoicePlayer = {
    speak: speakTextInSelectedLang,
    stop: stopAllVoice,
  };

  window.R5I18n = {
    t,
    getLang,
    setGlobalLanguage,
    applyDynamicTranslations: () => {
      translateTextNodes(currentUiLang);
      translateDynamicStatusTexts(currentUiLang);
    },
    speakLiveBriefing,
    speakTextInSelectedLang,
    stopAllVoice,
    maybeAutoSpeakAlert,
    openOnboardingTour,
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initR5AccessibilityAndI18n);
  } else {
    initR5AccessibilityAndI18n();
  }
})();
