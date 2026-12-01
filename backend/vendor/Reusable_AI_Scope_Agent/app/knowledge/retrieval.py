import re
from typing import Dict, Any, List, Optional

class DomainKnowledgeManager:
    """
    Comprehensive Domain Knowledge Manager (RAG Knowledge Engine)
    Provides deep, verified, structured clinical, academic, banking,
    cybersecurity, and legal reference knowledge across all major domains.
    """

    KNOWLEDGE_BASE = {
        "healthcare": [
            {
                "id": "paracetamol_ibuprofen",
                "drugs": ["paracetamol", "ibuprofen", "acetaminophen", "advil", "tylenol", "motrin"],
                "title": "Clinical Co-administration of Paracetamol and Ibuprofen",
                "interaction_type": "Permissible with standard precautions",
                "mechanism": "Paracetamol is a centrally active analgesic and antipyretic (acting mainly via central prostaglandin synthesis inhibition and cannabinoid/vanilloid receptor pathways). Ibuprofen is a non-steroidal anti-inflammatory drug (NSAID) that peripherally inhibits cyclooxygenase enzymes (COX-1 and COX-2), suppressing systemic inflammatory prostaglandin cascade.",
                "clinical_guidance": "Because they utilize distinct metabolic pathways (paracetamol metabolized primarily via hepatic glucuronidation/sulfation; ibuprofen via CYP2C9 and CYP2C8), concurrent administration or alternating dosing is clinically established for moderate pain and febrile states where single agents prove inadequate.",
                "precautions": "Maximum daily limits must be strictly adhered to: adults should not exceed 4,000 mg/day of paracetamol (reduced to 2,000–3,000 mg in chronic liver disease or alcohol use) and 1,200 mg/day of OTC ibuprofen (or up to 2,400 mg under direct medical supervision). Always ingest ibuprofen with a full meal or glass of milk to shield gastric mucosa against NSAID-induced erosions. Contraindicated in active peptic ulcer disease, severe renal insufficiency, or severe heart failure.",
                "key_takeaways": [
                    "Different biochemical mechanisms provide additive pain relief without cross-toxicity at normal doses.",
                    "Alternate every 3-4 hours or take concurrently if pain is severe, respecting maximum daily caps.",
                    "Check labels of cough/cold multi-symptom products to avoid unintentional accidental overdose."
                ]
            },
            {
                "id": "aspirin_warfarin",
                "drugs": ["aspirin", "warfarin", "coumadin", "blood thinner", "anticoagulant"],
                "title": "Dangerous Synergistic Hemorrhagic Risk: Aspirin and Warfarin",
                "interaction_type": "Major Clinical Contraindication",
                "mechanism": "Aspirin permanently acetylates platelet COX-1, irreversibly eliminating platelet thromboxane A2 production for the platelet lifespan (7–10 days). Warfarin antagonizes vitamin K epoxide reductase, depleting functional clotting factors II, VII, IX, and X, along with regulatory proteins C and S.",
                "clinical_guidance": "Combining potent antiplatelet activity with systemic anticoagulation creates profound impairment of secondary and primary hemostasis. Concomitant use is only indicated under strict cardiology/hematology protocols (e.g., mechanical prosthetic heart valves with recent acute coronary syndrome) accompanied by rigorous INR monitoring.",
                "precautions": "Major elevated risk of fatal gastrointestinal hemorrhage, retroperitoneal bleeding, and hemorrhagic stroke. Patients must seek emergency care immediately upon experiencing signs of occult bleeding: tarry/black stools, coffee-ground emesis, unexpected hematomas, or persistent hematuria.",
                "key_takeaways": [
                    "Drastically multiplies major bleeding episodes (2- to 3-fold increase).",
                    "Never initiate self-medication with aspirin (including cardioprotective baby aspirin) while on warfarin without hematologist clearance.",
                    "Monitor International Normalized Ratio (INR) routinely."
                ]
            },
            {
                "id": "metformin_alcohol",
                "drugs": ["metformin", "alcohol", "glucophage", "ethanol", "wine", "beer", "whiskey"],
                "title": "Metformin and Alcohol: Potentiation of Lactic Acidosis",
                "interaction_type": "Moderate to Severe Adverse Reaction",
                "mechanism": "Metformin reduces hepatic gluconeogenesis and inhibits mitochondrial respiratory chain complex I, causing a slight systemic increase in lactate levels. Ethanol metabolism via alcohol dehydrogenase sharply elevates the intracellular NADH/NAD+ ratio, diverting pyruvate toward lactate synthesis and suppressing hepatic lactate clearance.",
                "clinical_guidance": "Concomitant acute intoxication or chronic high-volume alcohol consumption drastically impairs the body's capacity to metabolize lactate, potentially precipitating life-threatening Metformin-Associated Lactic Acidosis (MALA), with reported mortality rates of up to 30–50%.",
                "precautions": "Alcohol also precipitates sudden hypoglycemic episodes in diabetics by blunting counter-regulatory glycogenolysis. Patients prescribed metformin must strictly limit or completely abstain from binge drinking and avoid consuming alcohol on an empty stomach.",
                "key_takeaways": [
                    "Binge alcohol consumption while on metformin poses severe risk of lactic acidosis.",
                    "Symptoms include deep rapid breathing, muscle cramping, hypothermia, abdominal pain, and lethargy.",
                    "Requires immediate emergency hospitalization."
                ]
            },
            {
                "id": "lisinopril_potassium",
                "drugs": ["lisinopril", "potassium", "ace inhibitor", "prinivil", "zestril", "salt substitute"],
                "title": "ACE Inhibitors (Lisinopril) and Potassium Supplementation",
                "interaction_type": "Hyperkalemia Hazard",
                "mechanism": "Lisinopril inhibits Angiotensin-Converting Enzyme (ACE), blocking the conversion of Angiotensin I to Angiotensin II. This suppresses aldosterone secretion in the adrenal cortex, diminishing renal excretion of potassium in the distal tubules.",
                "clinical_guidance": "Simultaneous intake of potassium supplements, potassium-sparing diuretics (e.g., spironolactone), or potassium-enriched dietary salt substitutes can cause rapid accumulation of serum potassium above safe physiological thresholds (> 5.5 mEq/L).",
                "precautions": "Severe hyperkalemia can trigger fatal cardiac arrhythmias, including ventricular fibrillation and asystole. Routine serum electrolyte and creatinine monitoring is mandatory within 1-2 weeks of initiating or adjusting ACE inhibitors.",
                "key_takeaways": [
                    "Avoid high-dose potassium supplements and potassium-based table salt substitutes without physician supervision.",
                    "Watch for muscle weakness, numbness, tingling, and palpitations.",
                    "Monitor renal function panels regularly."
                ]
            },
            {
                "id": "omeprazole_clopidogrel",
                "drugs": ["omeprazole", "clopidogrel", "plavix", "prilosec", "ppi"],
                "title": "CYP2C19 Interaction between Omeprazole and Clopidogrel",
                "interaction_type": "Pharmacokinetic Efficacy Reduction",
                "mechanism": "Clopidogrel is an inactive prodrug requiring two-step hepatic bioactivation, heavily reliant on cytochrome P450 isoenzyme CYP2C19. Omeprazole is a competitive inhibitor of CYP2C19.",
                "clinical_guidance": "Omeprazole decreases the concentration of clopidogrel's active thiol metabolite by up to 45%, blunting its antiplatelet effect and significantly increasing the risk of stent thrombosis and recurrent myocardial infarction.",
                "precautions": "If gastroprotection is required in patients on clopidogrel, alternative acid suppressants that do not strongly inhibit CYP2C19 (such as pantoprazole or famotidine) should be substituted.",
                "key_takeaways": [
                    "Omeprazole diminishes the cardiovascular protection provided by clopidogrel.",
                    "Substitute with pantoprazole or an H2 blocker when PPI therapy is essential.",
                    "Never alter cardiac antiplatelet therapy without cardiologist consultation."
                ]
            }
        ],
        "education": [
            {
                "id": "pythagorean_theorem",
                "keywords": ["pythagorean", "math", "geometry", "triangle", "hypotenuse", "right angle"],
                "title": "The Pythagorean Theorem & Geometric Principles",
                "core_concept": "In any right-angled Euclidean triangle, the area of the square whose side is the hypotenuse (the side opposite the right angle, c) is equal to the sum of the areas of the squares on the other two legs (a and b).",
                "mathematical_formula": "a² + b² = c²  ==>  c = √(a² + b²)",
                "detailed_explanation": "The theorem applies exclusively to right-angled triangles (where one angle equals exactly 90 degrees or π/2 radians). If a and b denote the perpendicular legs and c represents the longest side (hypotenuse):\n1. For side lengths 3 and 4: 3² + 4² = 9 + 16 = 25. Thus c = √25 = 5 (a classic Pythagorean triple).\n2. Coordinate Geometry Application: The distance formula between two Cartesian points (x₁, y₁) and (x₂, y₂) is derived directly from Pythagoras: d = √((x₂ - x₁)² + (y₂ - y₁)²).\n3. Trigonometric Identity: Dividing the equation by c² yields (a/c)² + (b/c)² = 1, which translates into the fundamental identity: sin²(θ) + cos²(θ) = 1.",
                "illustrative_example": "If a ladder is placed 6 meters away from a vertical wall and touches the wall at a height of 8 meters, the minimum ladder length required is: c = √(6² + 8²) = √(36 + 64) = √100 = 10 meters."
            },
            {
                "id": "newtons_laws",
                "keywords": ["physics", "newton", "force", "motion", "gravity", "acceleration", "inertia", "action reaction"],
                "title": "Sir Isaac Newton's Three Fundamental Laws of Classical Mechanics",
                "core_concept": "Newton's laws formulate the foundational bridge between a physical body and the net forces acting upon it, governing classical macroscopic mechanics.",
                "mathematical_formula": "1st Law: ∑F = 0 => dv/dt = 0; 2nd Law: F_net = m·a = dp/dt; 3rd Law: F_AB = -F_BA",
                "detailed_explanation": "1. **First Law (Law of Inertia):** An object at rest remains at rest, and an object in uniform motion continues in a straight line at constant velocity, unless acted upon by a non-zero external net force.\n2. **Second Law (Fundamental Equation of Dynamics):** The rate of change of momentum of a body is directly proportional to the applied force. With constant mass, Force equals Mass times Acceleration (F = m·a). Force is measured in Newtons (1 N = 1 kg·m/s²).\n3. **Third Law (Action-Reaction Principle):** For every action, there is an equal and opposite reaction. If Object A exerts a force on Object B, Object B simultaneously exerts an equal magnitude force in the exact opposite direction on Object A.",
                "illustrative_example": "Rocket Propulsion: Burning fuel expels high-velocity exhaust gases downward (action force). The escaping gas exerts an equal and opposite upward thrust force on the rocket structure (reaction force), accelerating the vehicle into orbit even in the vacuum of space where no air is present to push against."
            },
            {
                "id": "calculus_derivatives",
                "keywords": ["calculus", "derivative", "differentiation", "integral", "limit", "rate of change"],
                "title": "Fundamentals of Differential and Integral Calculus",
                "core_concept": "Calculus is the mathematical study of continuous change, split into differential calculus (instantaneous rates of change, slopes of curves) and integral calculus (accumulation of quantities, areas under curves).",
                "mathematical_formula": "f'(x) = lim_{h -> 0} [f(x + h) - f(x)] / h; Fundamental Theorem: ∫[a to b] f(x) dx = F(b) - F(a)",
                "detailed_explanation": "1. **The Derivative:** Represents the instantaneous rate of change of a function. Geometrically, it provides the exact slope of the tangent line to the function at any point x.\n2. **Power Rule:** d/dx [x^n] = n·x^(n-1). For example, if f(x) = x³, then f'(x) = 3x².\n3. **Product & Chain Rules:** Essential for composite functions: d/dx [f(g(x))] = f'(g(x)) · g'(x).\n4. **The Integral:** Reverses differentiation (anti-derivative) and computes the continuous sum of infinitesimally thin rectangles under a curve.\n5. **Fundamental Theorem of Calculus:** Unifies differentiation and integration, proving that differentiation and definite integration are inverse operations.",
                "illustrative_example": "Kinematics: If an object's position over time is s(t) = 5t², its velocity is the first derivative v(t) = s'(t) = 10t, and its acceleration is the second derivative a(t) = v'(t) = 10 m/s²."
            },
            {
                "id": "photosynthesis_biology",
                "keywords": ["photosynthesis", "biology", "chloroplast", "atp", "glucose", "chlorophyll", "plants"],
                "title": "Biochemistry of Photosynthesis: Light and Dark Reactions",
                "core_concept": "The biochemical process by which photoautotrophic organisms (green plants, algae, cyanobacteria) convert solar photon energy into stable chemical energy stored in carbohydrates.",
                "mathematical_formula": "6CO₂ + 6H₂O + Photons (Light) ➔ C₆H₁₂O₆ (Glucose) + 6O₂",
                "detailed_explanation": "1. **Light-Dependent Reactions (Thylakoid Membrane):** Photons strike chlorophyll pigments in Photosystems II and I. Water molecules are photolytically split (photolysis), releasing O₂ as a byproduct. High-energy electron transport generates ATP via photophosphorylation and reduces NADP+ to NADPH.\n2. **Light-Independent Reactions / Calvin Cycle (Stroma):** The enzyme RuBisCO fixes atmospheric CO₂ onto ribulose-1,5-bisphosphate (RuBP). Using ATP and NADPH from the light reactions, the cycle synthesizes glyceraldehyde-3-phosphate (G3P), which is enzymatically assembled into glucose and sucrose.",
                "illustrative_example": "Without photosynthesis, terrestrial carbon fixation would halt, atmospheric oxygen would deplete, and foundational trophic food webs would collapse."
            }
        ],
        "banking": [
            {
                "id": "wire_transfers_clearing",
                "keywords": ["wire", "transfer", "ach", "swift", "routing", "fedwire", "settlement", "clearing"],
                "title": "Wire Transfers (Fedwire/SWIFT) vs. ACH Batch Electronic Transfers",
                "summary": "Electronic fund transfers operate through distinct financial rails depending on transaction urgency, finality, and cross-border requirements.",
                "detailed_explanation": "1. **Wire Transfers (Real-Time Gross Settlement / RTGS):**\n   - Handled via networks such as Fedwire (US Domestic) and CHIPS/SWIFT (International messaging).\n   - Each transfer is processed and settled individually in real time with immediate irrevocable finality.\n   - High speed (typically minutes to hours) with higher service fees ($15–$50).\n2. **ACH Transfers (Automated Clearing House):**\n   - Operated by the Federal Reserve and The Clearing House (Nacha governing rules).\n   - Transactions are aggregated into batches and cleared in cycles (Same-Day ACH or 1–3 business days).\n   - Economical or free for retail payroll direct deposits and utility recurring debits.\n3. **Key Information Required:**\n   - Originating and beneficiary legal names.\n   - 9-digit ABA Routing Transit Number (for US domestic institutions) or 8/11-character SWIFT/BIC code.\n   - Beneficiary Account Number or International Bank Account Number (IBAN).",
                "security_guidance": "Wire transfers are permanent once posted. Always verbally confirm wire instructions over a verified phone number before authorizing large disbursements to prevent Business Email Compromise (BEC) wire fraud."
            },
            {
                "id": "card_fraud_disputes",
                "keywords": ["lost", "stolen", "card", "debit", "credit", "fraud", "chargeback", "regulation e", "regulation z"],
                "title": "Lost/Stolen Cards, Fraud Reporting, and Consumer Dispute Protections",
                "summary": "Federal consumer financial regulations govern consumer liability limits and dispute rights for unauthorized payment transactions.",
                "detailed_explanation": "1. **Emergency Action Steps:**\n   - Step 1: Open your mobile banking app or online portal and toggle the instant 'Freeze/Lock Card' feature.\n   - Step 2: Call the financial institution's 24/7 dedicated fraud telephone department.\n   - Step 3: Review transaction ledger for unauthorized postings and demand immediate card deactivation and reissuance.\n2. **Legal Protections & Liability Caps:**\n   - **Credit Cards (Regulation Z / Truth in Lending Act):** Consumer liability for unauthorized charges is legally capped at a maximum of $50, and most major card networks (Visa, Mastercard, Amex) extend voluntary 100% Zero Liability protections.\n   - **Debit Cards & Electronic Fund Transfers (Regulation E):**\n     • Reported before any unauthorized transactions or within 2 business days: maximum $50 liability.\n     • Reported after 2 business days but within 60 calendar days of statement date: liability up to $500.\n     • Reported after 60 calendar days: unlimited consumer liability for funds drained from linked accounts.",
                "security_guidance": "Never provide your Card Verification Value (CVV), PIN, or One-Time Password (OTP) to anyone claiming to represent bank fraud prevention. Banks will never ask for your authentication codes over incoming calls."
            },
            {
                "id": "compound_interest_savings",
                "keywords": ["interest", "compound", "apy", "apr", "savings", "hysa", "cd", "deposit"],
                "title": "Compound Interest Dynamics, Annual Percentage Yield (APY) & Wealth Growth",
                "summary": "Understanding how interest compounds on deposit instruments versus credit facilities.",
                "detailed_explanation": "1. **The Compound Interest Formula:** A = P(1 + r/n)^(n·t)\n   - Where P = principal sum, r = annual nominal interest rate, n = compounding frequency per year, t = time in years.\n2. **APR vs APY:**\n   - **APR (Annual Percentage Rate):** Reflects the simple yearly interest without factoring in compounding effects.\n   - **APY (Annual Percentage Yield):** Reflects the total compound return over one full year including compound compounding. APY = (1 + r/n)^n - 1.\n3. **Deposit Insurance:** Deposits in covered US institutions are insured up to $250,000 per depositor, per insured bank, per ownership category through the Federal Deposit Insurance Corporation (FDIC) or National Credit Union Administration (NCUA).",
                "security_guidance": "High Yield Savings Accounts (HYSA) and Certificates of Deposit (CD) offer predictable compounding without market volatility risk within insured limits."
            }
        ],
        "cybersecurity": [
            {
                "id": "owasp_top_10",
                "keywords": ["owasp", "vulnerability", "injection", "sql injection", "xss", "cross site", "csrf", "idor", "auth"],
                "title": "OWASP Top Web Application Vulnerabilities & Defensive Remediation",
                "summary": "The Open Worldwide Application Security Project (OWASP) Top 10 documents the most critical security risks facing modern web applications.",
                "detailed_explanation": "1. **Injection Vulnerabilities (e.g., SQL Injection - SQLi):**\n   - *Mechanism:* Occurs when untrusted user input is directly concatenated into database query interpreters without sanitization.\n   - *Defensive Remediation:* Always use **Parameterized Prepared Statements** or Object-Relational Mappers (ORMs). Never dynamically format raw SQL strings: `cursor.execute('SELECT * FROM users WHERE id = %s', (user_id,))`.\n2. **Broken Access Control & Insecure Direct Object References (IDOR):**\n   - *Mechanism:* System fails to enforce server-side authorization checks, allowing an authenticated user to alter resource identifiers (e.g. `/api/invoices/1004` to `/1005`) and view another user's private data.\n   - *Defensive Remediation:* Enforce strict server-side role-based (RBAC) or attribute-based (ABAC) authorization checks tied to the verified session token on every single endpoint invocation.\n3. **Cross-Site Scripting (XSS):**\n   - *Mechanism:* Malicious JavaScript injected into web application pages executes in unsuspecting visitors' browsers, exfiltrating session cookies or hijacking DOM.\n   - *Defensive Remediation:* Implement contextual output encoding, strict Content Security Policy (CSP) HTTP response headers, and modern frameworks with automatic DOM escaping (React, Angular, Vue).",
                "security_guidance": "Apply defense-in-depth: combine strict input validation, principle of least privilege database accounts, web application firewalls (WAF), and automated static/dynamic code analysis (SAST/DAST)."
            },
            {
                "id": "cryptography_fundamentals",
                "keywords": ["cryptography", "encryption", "rsa", "aes", "hash", "sha256", "pki", "tls", "ssl", "public key"],
                "title": "Principles of Symmetric, Asymmetric Cryptography and Secure Hashing",
                "summary": "Cryptographic algorithms establish confidentiality, integrity, non-repudiation, and authentication across networks.",
                "detailed_explanation": "1. **Symmetric Encryption (e.g., AES-256-GCM):**\n   - Uses a single shared secret key for both encryption and decryption.\n   - Exceptionally fast; ideal for encrypting data at rest (databases, file systems) and high-volume data in transit.\n   - Galois/Counter Mode (GCM) provides Authenticated Encryption with Associated Data (AEAD), ensuring both confidentiality and tamper detection.\n2. **Asymmetric / Public-Key Cryptography (e.g., RSA, ECC, Ed25519):**\n   - Employs a mathematically linked keypair: a publicly distributed Public Key for encryption or signature verification, and a private Private Key retained securely by the owner.\n   - Enables key exchange (Diffie-Hellman) across unencrypted public channels and digital signatures for code signing and TLS.\n3. **Cryptographic Hash Functions (e.g., SHA-256, SHA-3) & Password Storage:**\n   - One-way mathematical algorithms producing fixed-length digests with avalanche property.\n   - *Critical Rule for Passwords:* Never use fast general hashes (MD5, SHA-1, or bare SHA-256) for passwords. Always use slow, salted, memory-hard key derivation functions: **Argon2id**, **bcrypt**, or **PBKDF2**.",
                "security_guidance": "Never invent proprietary cryptographic ciphers or random number generators. Always rely on standard, peer-vetted implementations (such as OpenSSL, WebCrypto API, or Libsodium)."
            },
            {
                "id": "zero_trust_mfa",
                "keywords": ["zero trust", "mfa", "2fa", "authentication", "fido2", "webauthn", "phishing resistant"],
                "title": "Zero Trust Architecture & Phishing-Resistant Multi-Factor Authentication",
                "summary": "Modern cybersecurity discards perimeter-only security models in favor of continuous verification.",
                "detailed_explanation": "1. **Core Zero Trust Axiom:** 'Never Trust, Always Verify.' Every request—regardless of originating inside the corporate intranet or from the public internet—must be authenticated, authorized, and cryptographically inspected before access is granted.\n2. **MFA Authentication Factors:**\n   - Knowledge: Something you know (password, passphrase).\n   - Possession: Something you have (hardware security key, authenticator app, smart card).\n   - Inherence: Something you are (biometrics: fingerprint, facial scan).\n3. **Phishing-Resistant Authentication:**\n   - Traditional SMS OTP and push notifications are vulnerable to SIM swapping and Adversary-in-the-Middle (AitM) phishing proxies.\n   - FIDO2 / WebAuthn hardware security keys (YubiKeys) provide cryptographic origin binding to the exact browser domain, making credential interception mathematically impossible.",
                "security_guidance": "Enforce least privilege access (JIT/JEA), segment networks into micro-perimeters, and mandate phishing-resistant hardware keys for all privileged administrative accounts."
            }
        ],
        "legal": [
            {
                "id": "contract_fundamentals",
                "keywords": ["contract", "agreement", "offer", "acceptance", "consideration", "breach", "damages", "liability"],
                "title": "Essential Elements of a Legally Binding Contract & Breach Remedies",
                "summary": "Fundamental common-law principles governing the formation, validity, and enforcement of contractual obligations.",
                "detailed_explanation": "1. **The Core Elements of a Valid Contract:**\n   - **Offer:** A clear, definite manifestation of willingness to enter into a bargain, communicating terms so that a reasonable person understands acceptance will seal the deal.\n   - **Acceptance:** Unequivocal agreement to the exact terms of the offer ('mirror image rule' in common law; modified under Uniform Commercial Code § 2-207 for sales of goods).\n   - **Consideration:** A bargained-for exchange of legal value. Each party must incur a legal detriment or confer a benefit (e.g., payment of funds in exchange for software licensing or services). Past consideration or moral obligations do not suffice.\n   - **Legal Capacity:** Parties must possess mental competency, be of legal majority age (generally 18), and not be under acute duress, coercion, or undue influence.\n   - **Legality of Purpose:** Contracts involving illegal subject matter or violating established public policy are void ab initio (void from inception).\n2. **Remedies for Breach of Contract:**\n   - **Compensatory (Expectation) Damages:** Monetary award intended to place the non-breaching party in the financial position they would have enjoyed had the contract been fully performed.\n   - **Consequential Damages:** Indirect losses foreseeable by both parties at the time of contract execution.\n   - **Specific Performance:** An equitable court remedy compelling the breaching party to perform the contractual obligation, awarded almost exclusively when the subject matter is unique (e.g., real estate or rare artworks) where financial restitution is inadequate.",
                "legal_guidance": "Always reduce material commercial covenants into signed written agreements with clear termination, dispute resolution, governing law, and limitation of liability clauses."
            },
            {
                "id": "gdpr_privacy_principles",
                "keywords": ["gdpr", "privacy", "data protection", "ccpa", "personal data", "consent", "dpo"],
                "title": "Data Privacy Frameworks: EU GDPR Core Principles & Consumer Rights",
                "summary": "Regulatory frameworks governing the processing, storage, and cross-border transfer of personal data.",
                "detailed_explanation": "1. **Seven Foundational Principles under GDPR Article 5:**\n   - *Lawfulness, Fairness, and Transparency:* Clear legal basis required (consent, contract fulfillment, legal obligation, vital interest, public task, or legitimate interest).\n   - *Purpose Limitation:* Data must be collected for specified, explicit, and legitimate purposes and not processed incompatible with those purposes.\n   - *Data Minimization:* Collection strictly limited to what is necessary in relation to the stated purpose.\n   - *Accuracy:* Every reasonable step must be taken to ensure inaccurate data is erased or rectified promptly.\n   - *Storage Limitation:* Kept in identifiable form for no longer than strictly necessary.\n   - *Integrity and Confidentiality:* Processed securely against unauthorized access, loss, or destruction.\n   - *Accountability:* The data controller must be able to demonstrate verifiable compliance with all principles.\n2. **Key Data Subject Rights:**\n   - Right to access personal data (SARs).\n   - Right to rectification (correction of inaccurate data).\n   - Right to erasure ('Right to be Forgotten').\n   - Right to data portability in structured, machine-readable format.",
                "legal_guidance": "Organizations processing EU resident data face administrative fines up to €20 million or 4% of total worldwide annual turnover for severe violations."
            },
            {
                "id": "intellectual_property_types",
                "keywords": ["intellectual property", "ip", "copyright", "trademark", "patent", "trade secret", "licensing"],
                "title": "Intellectual Property Categorization: Patents, Copyrights, Trademarks, Trade Secrets",
                "summary": "Legal frameworks protecting intangible creations of the human intellect.",
                "detailed_explanation": "1. **Patents:**\n   - Protects novel, useful, and non-obvious inventions, machines, processes, or compositions of matter.\n   - Grants exclusive commercial right to exclude others from making, using, or selling the invention for a limited term (typically 20 years from filing date).\n2. **Copyright:**\n   - Protects original works of authorship fixed in a tangible medium of expression (source code, books, music, artistic illustrations, architectural blueprints).\n   - Protects the specific expression of ideas, not the underlying ideas, facts, or concepts themselves. Lasts generally for the life of the author plus 70 years.\n3. **Trademarks:**\n   - Protects distinctive words, phrases, logos, symbols, or trade dress used in commerce to indicate the commercial source and origin of goods or services.\n   - Can endure indefinitely provided continuous commercial use and periodic renewal.\n4. **Trade Secrets:**\n   - Protects confidential proprietary business or technical information providing competitive economic advantage (e.g., proprietary algorithms, formulas, customer lists).\n   - Requires active and reasonable efforts to maintain secrecy (NDAs, encrypted access controls).",
                "legal_guidance": "Ensure all company employee and independent contractor agreements include explicit present assignment of intellectual property clauses ('hereby assigns') to secure clean institutional ownership."
            }
        ]
    }

    @classmethod
    def retrieve(cls, domain: str, query: str) -> List[Dict[str, Any]]:
        """
        Retrieves relevant domain knowledge based on keyword, semantic, and topic matching.
        Supports single domains and multi-domain search.
        """
        d_lower = domain.lower()
        query_lower = query.lower()
        search_domains = []

        if "multi" in d_lower or "omni" in d_lower:
            search_domains = ["healthcare", "education", "banking", "cybersecurity", "legal"]
        elif "health" in d_lower or "drug" in d_lower:
            search_domains = ["healthcare"]
        elif "educat" in d_lower:
            search_domains = ["education"]
        elif "bank" in d_lower:
            search_domains = ["banking"]
        elif "cyber" in d_lower or "security" in d_lower:
            search_domains = ["cybersecurity"]
        elif "legal" in d_lower or "law" in d_lower:
            search_domains = ["legal"]
        else:
            search_domains = ["healthcare", "education", "banking", "cybersecurity", "legal"]

        matched = []
        for d in search_domains:
            articles = cls.KNOWLEDGE_BASE.get(d, [])
            for doc in articles:
                score = 0
                if "drugs" in doc:
                    for drug in doc["drugs"]:
                        if drug in query_lower:
                            score += 5
                if "keywords" in doc:
                    for kw in doc["keywords"]:
                        if kw in query_lower:
                            score += 4
                if "title" in doc:
                    for word in doc["title"].lower().split():
                        if len(word) > 3 and word in query_lower:
                            score += 2

                if score > 0:
                    matched.append((score, doc, d))

        matched.sort(key=lambda x: x[0], reverse=True)
        return [item[1] for item in matched]
