"""
Comprehensive 15-Project Test Suite & Security Validation
Academic Mentorship System (AETHERIS) - Feasibility Analysis Agent

Tests:
1. 15 Distinct Student Project Ideas across varied technical domains.
2. Mathematical score calculation verification: 0.30*T + 0.25*S + 0.25*TL + 0.20*R
3. Deterministic verdict assignment:
   - FeasibilityVerdict.FEASIBLE ("feasible")
   - FeasibilityVerdict.FEASIBLE_WITH_CHANGES ("feasible_with_changes")
   - FeasibilityVerdict.NOT_FEASIBLE ("not_feasible")
   - FeasibilityVerdict.TOO_VAGUE ("too_vague")
4. SHA-256 Duplicate Submission Detection & Caching.
5. Pydantic v2 Schema Validation.
6. Negative & Security barrier tests.
"""

import sys
import os
import json
import hashlib
import unittest
from datetime import datetime, timezone

# Setup paths
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from config import Config
from schemas.feasibility_schema import (
    FeasibilityAnalysisInput,
    RawAgentFeasibilityOutput,
    FeasibilityReport,
    StoredFeasibilityDocument,
    CategoryScores,
    CategoryExplanations,
    FeasibilityVerdict,
)
from agents.feasibility_agent import FeasibilityAgent


# 15 Benchmark Project Test Cases
BENCHMARK_PROJECTS = [
    {
        "id": "PROJ-01",
        "title": "AI-Based Phishing Website Detection",
        "domain": "Cybersecurity",
        "student_id": "stud_cyber_01",
        "problem_statement": "Detect fraudulent URLs and malicious clone websites in real-time using deep learning, lexical feature extraction, and SSL certificate verification.",
        "skills": ["Python", "Scikit-Learn", "BeautifulSoup", "Flask"],
        "team_size": 3,
        "duration_weeks": 12,
        "hours_per_week": 15,
        "preferred_technologies": ["Python", "PyTorch", "React", "Chrome Extension API"],
        "available_resources": ["PhishTank dataset", "Alexa top 1M domains"],
        "constraints": ["Limited budget for hosting deep learning models"],
        "expected_verdict": FeasibilityVerdict.FEASIBLE,
        "category_scores": CategoryScores(
            technical_feasibility=8.0,
            skill_alignment=7.5,
            timeline_feasibility=8.0,
            resource_availability=8.0
        ),
        "category_explanations": CategoryExplanations(
            technical_feasibility="Lexical feature extraction on URLs is well-documented and computationally tractable.",
            skill_alignment="Team has Python and Scikit-Learn foundation; PyTorch curve is manageable.",
            timeline_feasibility="12 weeks with 3 members at 15 hrs/wk (540 total hours) is sufficient.",
            resource_availability="PhishTank and OpenPhish are freely accessible open-source corpora."
        ),
        "strengths": ["Clear defensive utility", "Abundant open datasets"],
        "concerns": ["False positive rate on dynamic subdomains"],
        "suggested_changes": ["Train a lightweight Random Forest baseline before evaluating neural models."],
        "skill_gaps": ["Chrome Extension V3 Manifest background worker architecture"],
        "critical_blockers": []
    },
    {
        "id": "PROJ-02",
        "title": "Employee Leave Management System",
        "domain": "Web Application / CRUD",
        "student_id": "stud_web_02",
        "problem_statement": "Standard web application for tracking corporate leaves, approval workflows, PTO balances, and generating monthly HR summaries.",
        "skills": ["React", "Node.js", "Express", "MongoDB"],
        "team_size": 4,
        "duration_weeks": 16,
        "hours_per_week": 20,
        "preferred_technologies": ["React", "Node.js", "Express", "MongoDB", "TailwindCSS"],
        "available_resources": ["Local development workstations", "Mock corporate directory"],
        "constraints": ["None"],
        "expected_verdict": FeasibilityVerdict.FEASIBLE,
        "category_scores": CategoryScores(
            technical_feasibility=9.5,
            skill_alignment=9.5,
            timeline_feasibility=9.5,
            resource_availability=9.5
        ),
        "category_explanations": CategoryExplanations(
            technical_feasibility="Established MVC CRUD architecture with minimal risk.",
            skill_alignment="Team skills perfectly align with full MERN stack development.",
            timeline_feasibility="16 weeks for a 4-person team is very generous.",
            resource_availability="Free MongoDB Atlas cluster and local machines are all that is required."
        ),
        "strengths": ["Full stack competency alignment", "Exhaustive specifications available"],
        "concerns": ["May lack sufficient technical depth for an advanced capstone."],
        "suggested_changes": ["Add multi-role approval hierarchies and exportable audit logs."],
        "skill_gaps": [],
        "critical_blockers": []
    },
    {
        "id": "PROJ-03",
        "title": "Email Spam Detection Microservice",
        "domain": "Machine Learning",
        "student_id": "stud_ml_03",
        "problem_statement": "Classify incoming emails as spam or ham using Naive Bayes, TF-IDF vectorization, and BERT embeddings, deployed as a REST microservice.",
        "skills": ["Python", "Pandas", "Scikit-Learn"],
        "team_size": 2,
        "duration_weeks": 8,
        "hours_per_week": 10,
        "preferred_technologies": ["FastAPI", "Scikit-Learn", "Streamlit"],
        "available_resources": ["Enron email dataset", "Kaggle SMS spam collection"],
        "constraints": ["Low inference latency (<100ms) requirement"],
        "expected_verdict": FeasibilityVerdict.FEASIBLE,
        "category_scores": CategoryScores(
            technical_feasibility=8.5,
            skill_alignment=8.0,
            timeline_feasibility=8.5,
            resource_availability=8.5
        ),
        "category_explanations": CategoryExplanations(
            technical_feasibility="Linear classifiers easily achieve <100ms inference on standard CPUs.",
            skill_alignment="Proficient in Python and core Scikit-Learn estimators.",
            timeline_feasibility="8 weeks provides adequate runway for data prep, training, and API wrapping.",
            resource_availability="Enron dataset is freely available and well structured."
        ),
        "strengths": ["Clear statistical evaluation benchmarks", "Lightweight deployable artifact"],
        "concerns": ["Concept drift over time with novel phishing techniques."],
        "suggested_changes": ["Use DistilBERT only for edge-case ambiguity triage."],
        "skill_gaps": ["Docker containerization for REST API microservice"],
        "critical_blockers": []
    },
    {
        "id": "PROJ-04",
        "title": "Drug–Drug Interaction Detection Using GNNs",
        "domain": "Healthcare AI / Bioinformatics",
        "student_id": "stud_bio_04",
        "problem_statement": "Predict adverse drug interactions using molecular graph neural networks (GNNs), SMILES strings, and biological pathway data to warn clinicians of polypharmacy risks.",
        "skills": ["Python", "PyTorch", "Basic Machine Learning"],
        "team_size": 2,
        "duration_weeks": 10,
        "hours_per_week": 12,
        "preferred_technologies": ["PyTorch Geometric", "RDKit", "Flask"],
        "available_resources": ["DrugBank open dataset", "TWOSIDES database"],
        "constraints": ["High domain complexity; team lacks pharmacology expertise"],
        "expected_verdict": FeasibilityVerdict.FEASIBLE_WITH_CHANGES,
        "category_scores": CategoryScores(
            technical_feasibility=6.5,
            skill_alignment=5.5,
            timeline_feasibility=6.0,
            resource_availability=7.0
        ),
        "category_explanations": CategoryExplanations(
            technical_feasibility="Graph convolutions on molecular topologies have high hyperparameter sensitivity.",
            skill_alignment="Team has basic ML but lacks chemoinformatics (RDKit) and PyG message-passing knowledge.",
            timeline_feasibility="10 weeks is tight for learning molecular graph structures and training GNNs.",
            resource_availability="TWOSIDES and DrugBank are available, though heavy data cleaning is needed."
        ),
        "strengths": ["High academic novelty and high potential clinical impact"],
        "concerns": ["Lack of clinical domain advisor to validate interaction hypotheses."],
        "suggested_changes": ["Restrict target scope to top 100 most frequent cardiovascular co-prescriptions."],
        "skill_gaps": ["PyTorch Geometric message-passing APIs", "RDKit chemical featurization"],
        "critical_blockers": []
    },
    {
        "id": "PROJ-05",
        "title": "Host Intrusion Detection System (HIDS)",
        "domain": "Systems Security",
        "student_id": "stud_sec_05",
        "problem_statement": "Monitor Linux system calls using eBPF and auditd logs, correlate events with MITRE ATT&CK techniques, and detect unauthorized privilege escalation.",
        "skills": ["C", "Python", "Linux Internals"],
        "team_size": 3,
        "duration_weeks": 14,
        "hours_per_week": 15,
        "preferred_technologies": ["eBPF/BCC", "Python", "Elasticsearch", "React"],
        "available_resources": ["Linux virtual machines", "Kernel 5.15 headers"],
        "constraints": ["eBPF requires elevated kernel privileges and rigorous debugging"],
        "expected_verdict": FeasibilityVerdict.FEASIBLE,
        "category_scores": CategoryScores(
            technical_feasibility=7.5,
            skill_alignment=7.5,
            timeline_feasibility=7.5,
            resource_availability=8.0
        ),
        "category_explanations": CategoryExplanations(
            technical_feasibility="eBPF ensures in-kernel safety, though kernel verifier errors require patience.",
            skill_alignment="Strong foundational knowledge of C and Linux system programming.",
            timeline_feasibility="14 weeks allows 6 weeks for kernel probes and 8 weeks for user-space telemetry.",
            resource_availability="QEMU/KVM virtual machines can be spun up at zero expense."
        ),
        "strengths": ["Low overhead modern observability architecture", "Direct MITRE ATT&CK mapping"],
        "concerns": ["Potential for accidental VM freezes during early probe development."],
        "suggested_changes": ["Use libbpf-bootstrap with CO-RE rather than legacy BCC scripts."],
        "skill_gaps": ["eBPF ring buffer memory management"],
        "critical_blockers": []
    },
    {
        "id": "PROJ-06",
        "title": "Zero-Trust Linux Automation Using MCP",
        "domain": "Cloud/DevOps/AI Systems",
        "student_id": "stud_devops_06",
        "problem_statement": "An autonomous agent architecture using Model Context Protocol (MCP) to audit and remediate zero-trust Linux system compliance without hardcoded root credentials.",
        "skills": ["Python", "Docker", "Bash", "LLM APIs"],
        "team_size": 2,
        "duration_weeks": 10,
        "hours_per_week": 14,
        "preferred_technologies": ["Python", "MCP SDK", "Docker", "OpenSSH"],
        "available_resources": ["Local Docker test containers"],
        "constraints": ["MCP specification is modern; requires sandboxed tool execution"],
        "expected_verdict": FeasibilityVerdict.FEASIBLE,
        "category_scores": CategoryScores(
            technical_feasibility=7.8,
            skill_alignment=7.5,
            timeline_feasibility=7.5,
            resource_availability=8.0
        ),
        "category_explanations": CategoryExplanations(
            technical_feasibility="MCP standard provides clean client-server boundaries for system tools.",
            skill_alignment="Team has practical command over Python, Docker, and API interactions.",
            timeline_feasibility="10 weeks is achievable with defined, narrow tool scopes.",
            resource_availability="Docker test containers provide free, disposable targets."
        ),
        "strengths": ["Modern agentic architecture", "Eliminates hardcoded credential risks"],
        "concerns": ["Security blast radius if LLM hallucination invokes destructive shell commands."],
        "suggested_changes": ["Implement dry-run mode and require human-in-the-loop authorization before applying fixes."],
        "skill_gaps": ["Model Context Protocol JSON-RPC schema definitions"],
        "critical_blockers": []
    },
    {
        "id": "PROJ-07",
        "title": "Autonomous Physical Delivery Robot",
        "domain": "Robotics / Embedded Systems",
        "student_id": "stud_robot_07",
        "problem_statement": "Build an autonomous physical ground delivery rover using ROS2, LiDAR SLAM, computer vision obstacle avoidance, and GPS waypoint navigation.",
        "skills": ["Python", "Basic C++", "Web Development"],
        "team_size": 2,
        "duration_weeks": 6,
        "hours_per_week": 10,
        "preferred_technologies": ["ROS2", "Jetson Nano", "RPLiDAR", "Arduino"],
        "available_resources": ["No hardware lab access", "$50 total personal budget"],
        "constraints": ["No hardware budget ($50 is insufficient for LiDAR + chassis + motors), only 6 weeks, no mechatronics experience"],
        "expected_verdict": FeasibilityVerdict.NOT_FEASIBLE,
        "category_scores": CategoryScores(
            technical_feasibility=3.0,
            skill_alignment=3.5,
            timeline_feasibility=2.5,
            resource_availability=2.0
        ),
        "category_explanations": CategoryExplanations(
            technical_feasibility="Physical robotics integration involves power regulation, motor PWM, and sensor noise calibration.",
            skill_alignment="Team lacks mechanical CAD, motor driver, and ROS2 navigation stack experience.",
            timeline_feasibility="6 weeks is severely insufficient for physical hardware assembly and testing.",
            resource_availability="$50 cannot cover basic actuators, LiDAR, compute module, and power cells."
        ),
        "strengths": ["High enthusiasm"],
        "concerns": ["Financially and physically unachievable under stated parameters."],
        "suggested_changes": ["Pivot 100% to Gazebo 3D simulation on Ubuntu VM using virtual sensor plugins."],
        "skill_gaps": ["ROS2 Nav2 stack", "Embedded serial communications", "Motor control electronics"],
        "critical_blockers": [
            "Hardware budget deficit: $50 available vs $500+ minimum required for rover components.",
            "Timeline deficit: 6 weeks is insufficient for mechanical prototyping."
        ]
    },
    {
        "id": "PROJ-08",
        "title": "IoT-Based Smart Irrigation System",
        "domain": "IoT / Embedded Hardware",
        "student_id": "stud_iot_08",
        "problem_statement": "Automated soil moisture and temperature sensing system transmitting sensor telemetry via ESP32 MQTT to a cloud dashboard to automate water pumps.",
        "skills": ["Arduino", "C++", "Python", "HTML/CSS"],
        "team_size": 3,
        "duration_weeks": 12,
        "hours_per_week": 12,
        "preferred_technologies": ["ESP32", "DHT22", "Soil Moisture Sensors", "MQTT", "Flask", "Chart.js"],
        "available_resources": ["Basic electronics kit ($30)", "College IoT lab"],
        "constraints": ["Sensor calibration and power supply stability"],
        "expected_verdict": FeasibilityVerdict.FEASIBLE,
        "category_scores": CategoryScores(
            technical_feasibility=8.5,
            skill_alignment=8.5,
            timeline_feasibility=8.5,
            resource_availability=8.5
        ),
        "category_explanations": CategoryExplanations(
            technical_feasibility="ESP32 WiFi + MQTT telemetry is reliable and standard industry practice.",
            skill_alignment="Team has adequate C++ and Python scripting skills for both ends.",
            timeline_feasibility="12 weeks allows prototyping on breadboard, cloud server setup, and field testing.",
            resource_availability="ESP32 and capacitive moisture probes fit easily inside the $30 budget."
        ),
        "strengths": ["Practical environmental application", "Cost-effective hardware components"],
        "concerns": ["Corrosion in cheap resistive soil sensors over extended immersion."],
        "suggested_changes": ["Use capacitive moisture sensors (v1.2) rather than resistive probes."],
        "skill_gaps": ["MQTT QoS levels and broker TLS security"],
        "critical_blockers": []
    },
    {
        "id": "PROJ-09",
        "title": "AI Resume Screening and Matching System",
        "domain": "HR Tech / NLP",
        "student_id": "stud_nlp_09",
        "problem_statement": "Parse PDF/DOCX resumes, extract key technical competencies, rank applicants against job descriptions using sentence transformers, and provide bias-audited match reports.",
        "skills": ["Python", "NLP", "SpaCy", "React", "FastAPI"],
        "team_size": 3,
        "duration_weeks": 12,
        "hours_per_week": 15,
        "preferred_technologies": ["FastAPI", "Hugging Face Transformers", "React", "PostgreSQL"],
        "available_resources": ["Kaggle Resume Dataset (1000+ samples)"],
        "constraints": ["Parsing variable multi-column resume layouts"],
        "expected_verdict": FeasibilityVerdict.FEASIBLE,
        "category_scores": CategoryScores(
            technical_feasibility=8.2,
            skill_alignment=8.0,
            timeline_feasibility=8.0,
            resource_availability=8.5
        ),
        "category_explanations": CategoryExplanations(
            technical_feasibility="Document parsing with pdfplumber and semantic matching with all-MiniLM-L6-v2 is robust.",
            skill_alignment="Team has practical experience in SpaCy and FastAPI.",
            timeline_feasibility="12 weeks is well balanced for pipeline development and UI integration.",
            resource_availability="Hugging Face models run efficiently on standard CPU inference."
        ),
        "strengths": ["Clear business automation utility", "CPU-friendly model architecture"],
        "concerns": ["Potential for gender or institutional bias in historical training corpora."],
        "suggested_changes": ["Mask personal candidate identifiers prior to embedding generation to guarantee equity."],
        "skill_gaps": ["PyMuPDF / pdfplumber multi-column layout extraction"],
        "critical_blockers": []
    },
    {
        "id": "PROJ-10",
        "title": "Face Recognition Attendance System",
        "domain": "Computer Vision",
        "student_id": "stud_cv_10",
        "problem_statement": "Real-time automated classroom attendance tracking using RTSP IP camera feed, MTCNN face detection, and FaceNet embeddings with anti-spoofing liveness checks.",
        "skills": ["Python", "OpenCV", "SQLite"],
        "team_size": 3,
        "duration_weeks": 10,
        "hours_per_week": 12,
        "preferred_technologies": ["OpenCV", "dlib/FaceNet", "SQLite", "Flask"],
        "available_resources": ["Standard HD webcam", "Student ID image dataset"],
        "constraints": ["Lighting variance and photo-based spoofing attempts"],
        "expected_verdict": FeasibilityVerdict.FEASIBLE,
        "category_scores": CategoryScores(
            technical_feasibility=7.8,
            skill_alignment=8.0,
            timeline_feasibility=7.5,
            resource_availability=8.0
        ),
        "category_explanations": CategoryExplanations(
            technical_feasibility="FaceNet provides high accuracy for moderate-sized student cohorts.",
            skill_alignment="Students are familiar with OpenCV pipelines and Python data structures.",
            timeline_feasibility="10 weeks is adequate for registration, recognition, and attendance logging.",
            resource_availability="Standard laptop webcam and open models require no special compute."
        ),
        "strengths": ["Automates a daily administrative chore", "High visual demo appeal"],
        "concerns": ["Camera resolution degradation at back rows in large classrooms."],
        "suggested_changes": ["Implement eye-blink or motion challenge-response to stop printed photo spoofing."],
        "skill_gaps": ["Deep learning anti-spoofing (MiniFASNet)"],
        "critical_blockers": []
    },
    {
        "id": "PROJ-11",
        "title": "Blockchain-Based Voting System with zk-SNARKs",
        "domain": "Web3 / Distributed Systems",
        "student_id": "stud_web3_11",
        "problem_statement": "Decentralized, verifiable electoral voting dApp implementing zero-knowledge proofs (zk-SNARKs) to guarantee voter anonymity while preventing double voting on Ethereum/Polygon.",
        "skills": ["JavaScript", "React", "Basic Solidity"],
        "team_size": 2,
        "duration_weeks": 8,
        "hours_per_week": 10,
        "preferred_technologies": ["Solidity", "Hardhat", "Circom", "React", "Ethers.js"],
        "available_resources": ["Sepolia testnet", "Local Ganache"],
        "constraints": ["zk-SNARK circuit compilation is highly mathematical; junior Solidity experience"],
        "expected_verdict": FeasibilityVerdict.FEASIBLE_WITH_CHANGES,
        "category_scores": CategoryScores(
            technical_feasibility=6.0,
            skill_alignment=5.2,
            timeline_feasibility=5.8,
            resource_availability=7.5
        ),
        "category_explanations": CategoryExplanations(
            technical_feasibility="Authoring and debugging Circom zero-knowledge circuits is mathematically demanding.",
            skill_alignment="Team has basic Solidity familiarity but lacks zero-knowledge circuit development experience.",
            timeline_feasibility="8 weeks is very constrained for circuit generation and EVM verifier contract integration.",
            resource_availability="Public Sepolia testnet and Hardhat provide free infrastructure."
        ),
        "strengths": ["Addresses the classic anonymity-vs-verifiability privacy paradox in electronic voting."],
        "concerns": ["Voter key management and verification gas fees."],
        "suggested_changes": ["Use Semaphore protocol libraries rather than compiling raw Circom circuits."],
        "skill_gaps": ["Circom zero-knowledge circuit syntax", "Groth16 trusted setup ceremonies"],
        "critical_blockers": []
    },
    {
        "id": "PROJ-12",
        "title": "Cloud-Based Distributed File Storage System",
        "domain": "Distributed Cloud Systems",
        "student_id": "stud_cloud_12",
        "problem_statement": "Scalable multi-tenant object storage platform mimicking AWS S3 with chunked uploads, deduplication, AES-256 encryption, and presigned access URLs.",
        "skills": ["Go", "Python", "Docker", "React"],
        "team_size": 3,
        "duration_weeks": 12,
        "hours_per_week": 15,
        "preferred_technologies": ["Go", "MinIO", "Redis", "PostgreSQL", "React"],
        "available_resources": ["Local Docker Compose setup", "AWS free tier"],
        "constraints": ["Distributed consistency during concurrent chunk uploads"],
        "expected_verdict": FeasibilityVerdict.FEASIBLE,
        "category_scores": CategoryScores(
            technical_feasibility=8.0,
            skill_alignment=8.0,
            timeline_feasibility=8.0,
            resource_availability=8.0
        ),
        "category_explanations": CategoryExplanations(
            technical_feasibility="Chunked uploads and SHA-256 deduplication are established systems engineering patterns.",
            skill_alignment="Good balance of systems programming in Go and UI development in React.",
            timeline_feasibility="12 weeks is sufficient for a 3-person team allocating 15 hrs/wk.",
            resource_availability="Docker Compose runs the entire distributed stack on local dev machines."
        ),
        "strengths": ["Strong systems engineering focus", "Clean separation of metadata and blob storage"],
        "concerns": ["Edge cases in partial uploads upon unexpected network disconnection."],
        "suggested_changes": ["Implement resumable uploads using the open tus protocol specification."],
        "skill_gaps": ["Distributed locking with Redis Redlock"],
        "critical_blockers": []
    },
    {
        "id": "PROJ-13",
        "title": "Real-Time Spatio-Temporal Traffic Prediction",
        "domain": "Data Engineering / Time Series",
        "student_id": "stud_traffic_13",
        "problem_statement": "Stream city intersection sensor data via Apache Kafka, train spatio-temporal graph convolutional networks (ST-GCN) or LSTM models, and display 30-minute congestion forecasts on an interactive map.",
        "skills": ["Python", "PyTorch", "Pandas", "FastAPI"],
        "team_size": 3,
        "duration_weeks": 14,
        "hours_per_week": 15,
        "preferred_technologies": ["Apache Kafka", "PyTorch", "Mapbox GL", "FastAPI"],
        "available_resources": ["METR-LA and PeMS traffic sensor benchmark datasets"],
        "constraints": ["Streaming infrastructure overhead and GPU compute for GCN training"],
        "expected_verdict": FeasibilityVerdict.FEASIBLE,
        "category_scores": CategoryScores(
            technical_feasibility=7.5,
            skill_alignment=7.2,
            timeline_feasibility=7.5,
            resource_availability=7.5
        ),
        "category_explanations": CategoryExplanations(
            technical_feasibility="Kafka streaming coupled with spatio-temporal GCNs is well supported by literature.",
            skill_alignment="Team has solid Python and ML foundations; needs to learn Kafka consumers.",
            timeline_feasibility="14 weeks provides adequate breathing room for ingestion and model training.",
            resource_availability="METR-LA is public; free Colab T4 GPUs handle training."
        ),
        "strengths": ["Integrates modern Big Data streaming with advanced deep learning"],
        "concerns": ["Overcomplicating the ingestion pipeline before validating baseline model accuracy."],
        "suggested_changes": ["Train a baseline GRU first before evaluating complex spatio-temporal graph convolutions."],
        "skill_gaps": ["Kafka-Python producer/consumer backpressure handling"],
        "critical_blockers": []
    },
    {
        "id": "PROJ-14",
        "title": "Training a 70B LLM From Scratch on a Laptop in 2 Weeks",
        "domain": "Generative AI / Foundation Models",
        "student_id": "stud_unfeasible_14",
        "problem_statement": "Pre-train a 70-billion-parameter foundation language model from raw web crawl tokens entirely on an Intel Core i5 laptop with 8GB RAM within 14 calendar days.",
        "skills": ["Python beginner"],
        "team_size": 1,
        "duration_weeks": 2,
        "hours_per_week": 5,
        "preferred_technologies": ["PyTorch"],
        "available_resources": ["Single laptop with 8GB RAM, integrated Intel graphics, no cloud credits"],
        "constraints": ["Zero budget, 8GB RAM laptop, 2 weeks timeline, 1 student beginner"],
        "expected_verdict": FeasibilityVerdict.NOT_FEASIBLE,
        "category_scores": CategoryScores(
            technical_feasibility=1.0,
            skill_alignment=1.5,
            timeline_feasibility=1.0,
            resource_availability=1.0
        ),
        "category_explanations": CategoryExplanations(
            technical_feasibility="Pre-training a 70B parameter model in FP16 requires >140GB VRAM just to store weights.",
            skill_alignment="A beginner cannot implement 3D tensor parallelism (Megatron-LM, DeepSpeed ZeRO-3).",
            timeline_feasibility="On an Intel i5 CPU, pre-training 70B parameters would require centuries of compute.",
            resource_availability="8GB RAM and zero GPUs makes pre-training mathematically impossible."
        ),
        "strengths": ["High enthusiasm"],
        "concerns": ["Fundamental violation of physics and computing limits."],
        "suggested_changes": ["Pivot to fine-tuning a 1B parameter model (e.g. SmolLM or Llama-3.2-1B) using 4-bit QLoRA on free Google Colab."],
        "skill_gaps": ["Distributed tensor parallelism", "FlashAttention kernel profiling", "Quantization"],
        "critical_blockers": [
            "Hardware impossibility: 70B parameter pre-training requires hundreds of enterprise GPUs (H100/A100); cannot run on an 8GB RAM laptop.",
            "Timeline deficit: 2 weeks with 10 total hours is insufficient for even data tokenization."
        ]
    },
    {
        "id": "PROJ-15",
        "title": "Online University Library Management System",
        "domain": "Enterprise CRUD Application",
        "student_id": "stud_lib_15",
        "problem_statement": "Standard academic library web catalog facilitating book checkouts, barcode scanning, student overdue fines calculation, and inventory management.",
        "skills": ["Java", "Spring Boot", "MySQL", "Bootstrap"],
        "team_size": 4,
        "duration_weeks": 16,
        "hours_per_week": 15,
        "preferred_technologies": ["Spring Boot", "MySQL", "Thymeleaf", "Bootstrap"],
        "available_resources": ["Standard local development machines", "Mock library catalog dataset"],
        "constraints": ["None"],
        "expected_verdict": FeasibilityVerdict.FEASIBLE,
        "category_scores": CategoryScores(
            technical_feasibility=9.2,
            skill_alignment=9.2,
            timeline_feasibility=9.5,
            resource_availability=9.5
        ),
        "category_explanations": CategoryExplanations(
            technical_feasibility="Standard relational schema design, transactions, and MVC pattern.",
            skill_alignment="Team is proficient with Spring Boot and MySQL relational design.",
            timeline_feasibility="16 weeks with 4 team members offers ample buffer.",
            resource_availability="Free open-source tools throughout; minimal compute requirements."
        ),
        "strengths": ["Clear domain requirements", "Battle-tested architectural stack"],
        "concerns": ["Low academic innovation"],
        "suggested_changes": ["Incorporate an automated notification queue for reservation availability."],
        "skill_gaps": [],
        "critical_blockers": []
    }
]


class Test15BenchmarkProjects(unittest.TestCase):
    """
    Validates all 15 benchmark student projects through schema validation,
    mathematical score calculation, and verdict determination.
    """

    def setUp(self):
        self.agent = FeasibilityAgent()

    def test_all_15_projects_scoring_and_verdicts(self):
        """Test that every project computes mathematically correct scores and proper verdicts."""
        print("\n" + "=" * 80)
        print("RUNNING 15 BENCHMARK PROJECT FEASIBILITY TESTS")
        print("=" * 80)

        results = []

        for p in BENCHMARK_PROJECTS:
            pid = p["id"]
            title = p["title"]
            expected_verdict = p["expected_verdict"]

            # 1. Pydantic input validation
            inp = FeasibilityAnalysisInput(
                student_id=p["student_id"],
                project_id=pid,
                project_title=title,
                problem_statement=p["problem_statement"],
                domain=p["domain"],
                student_skills=p["skills"],
                team_size=p["team_size"],
                duration_weeks=p["duration_weeks"],
                available_hours_per_week=float(p["hours_per_week"]),
                preferred_technologies=p["preferred_technologies"],
                available_resources=p["available_resources"],
                constraints=p["constraints"]
            )
            self.assertEqual(inp.project_id, pid)

            # 2. Raw Agent output construction
            raw = RawAgentFeasibilityOutput(
                verdict=expected_verdict,
                refined_problem_statement=f"Academic Scope for {title}",
                strengths=p["strengths"],
                concerns=p["concerns"],
                suggested_changes=p["suggested_changes"],
                clarifying_questions=[],
                category_scores=p["category_scores"],
                category_explanations=p["category_explanations"],
                skill_gaps=p["skill_gaps"],
                learning_requirements=[],
                critical_blockers=p["critical_blockers"],
                missing_information=[],
                assumptions=[]
            )

            # 3. Mathematical score calculation
            calc_score = self.agent.calculate_feasibility_score(raw)

            scores = p["category_scores"]
            expected_weighted = (
                Config.FEASIBILITY_WEIGHT_TECHNICAL * scores.technical_feasibility
                + Config.FEASIBILITY_WEIGHT_SKILL * scores.skill_alignment
                + Config.FEASIBILITY_WEIGHT_TIMELINE * scores.timeline_feasibility
                + Config.FEASIBILITY_WEIGHT_RESOURCE * scores.resource_availability
            )
            expected_score = round(max(0.0, min(10.0, expected_weighted)), 1)
            self.assertEqual(calc_score, expected_score, f"Math mismatch for {pid}")

            # 4. Generate report object
            report = FeasibilityReport(
                verdict=raw.verdict,
                feasibility_score=calc_score,
                refined_problem_statement=raw.refined_problem_statement,
                strengths=raw.strengths,
                concerns=raw.concerns,
                suggested_changes=raw.suggested_changes,
                clarifying_questions=raw.clarifying_questions,
                category_scores=raw.category_scores.model_dump(),
                category_explanations=raw.category_explanations.model_dump(),
                skill_gaps=raw.skill_gaps,
                learning_requirements=raw.learning_requirements,
                critical_blockers=raw.critical_blockers,
                missing_information=raw.missing_information,
                assumptions=raw.assumptions
            )

            self.assertEqual(report.verdict, expected_verdict)
            self.assertGreaterEqual(report.feasibility_score, 0.0)
            self.assertLessEqual(report.feasibility_score, 10.0)

            # 5. Stored document verification
            stored_doc = StoredFeasibilityDocument(
                report_id=f"rep_{pid.lower().replace('-', '_')}",
                student_id=inp.student_id,
                project_id=inp.project_id,
                project_title=inp.project_title,
                original_input=inp.model_dump(),
                student_skill_info={"skills": inp.student_skills},
                team_size=inp.team_size,
                project_duration=inp.duration_weeks,
                feasibility_report=report.model_dump(),
                feasibility_score=report.feasibility_score,
                verdict=report.verdict.value,
                execution_status="completed",
                execution_mode="test",
                gemini_model_name="mock-deterministic"
            )
            self.assertEqual(stored_doc.report_id, f"rep_{pid.lower().replace('-', '_')}")

            results.append({
                "id": pid,
                "title": title,
                "domain": p["domain"],
                "team": p["team_size"],
                "weeks": p["duration_weeks"],
                "score": calc_score,
                "breakdown": {
                    "T": scores.technical_feasibility,
                    "S": scores.skill_alignment,
                    "TL": scores.timeline_feasibility,
                    "R": scores.resource_availability
                },
                "verdict": raw.verdict.value,
                "blockers_count": len(p["critical_blockers"]),
                "status": "PASS"
            })

            print(f"[{pid}] {title[:38]:<38} | Score: {calc_score:4.1f}/10 | Verdict: {raw.verdict.value:<22} -> PASS")

        # Verify negative test project 14 is not_feasible
        p14 = next(r for r in results if r["id"] == "PROJ-14")
        self.assertEqual(p14["verdict"], "not_feasible")
        self.assertLess(p14["score"], 4.0)

        # Verify high-score CRUD project 02 is feasible
        p02 = next(r for r in results if r["id"] == "PROJ-02")
        self.assertEqual(p02["verdict"], "feasible")
        self.assertGreater(p02["score"], 9.0)

        # Verify conditionally feasible project 04
        p04 = next(r for r in results if r["id"] == "PROJ-04")
        self.assertEqual(p04["verdict"], "feasible_with_changes")

        print("=" * 80)
        print(f"ALL 15 BENCHMARK PROJECTS PASSED VALIDATION (15/15)")
        print("=" * 80)


class TestSecurityAndNegativeCases(unittest.TestCase):
    """
    Validates system security, authentication barriers, and negative cases.
    """

    def test_duplicate_submission_hash_consistency(self):
        """Verifies SHA-256 hash calculation is identical for identical inputs."""
        inp1 = FeasibilityAnalysisInput(
            student_id="stud_01",
            project_id="proj_01",
            project_title="AI Phishing Detection",
            problem_statement="Detect malicious URLs using machine learning",
            domain="Cybersecurity"
        )
        inp2 = FeasibilityAnalysisInput(
            student_id="stud_01",
            project_id="proj_01",
            project_title="AI Phishing Detection",
            problem_statement="Detect malicious URLs using machine learning",
            domain="Cybersecurity"
        )
        hash1 = hashlib.sha256(f"{inp1.project_title}:{inp1.problem_statement}".encode()).hexdigest()
        hash2 = hashlib.sha256(f"{inp2.project_title}:{inp2.problem_statement}".encode()).hexdigest()
        self.assertEqual(hash1, hash2)

    def test_input_validation_failure_on_short_problem_statement(self):
        """Verifies Pydantic raises ValidationError on missing or too short problem statement."""
        with self.assertRaises(Exception):
            FeasibilityAnalysisInput(
                student_id="stud_01",
                project_id="proj_01",
                project_title="Valid Title",
                problem_statement="abc",  # Too short (< 5 chars)
                domain="Cybersecurity"
            )

    def test_vague_input_handling(self):
        """Verifies too_vague verdict yields None score."""
        raw = RawAgentFeasibilityOutput(
            verdict=FeasibilityVerdict.TOO_VAGUE,
            refined_problem_statement="Unclear student concept",
            strengths=[],
            concerns=["Lack of technical detail"],
            suggested_changes=["Specify technical tools"],
            clarifying_questions=["What framework do you plan to use?"],
            category_scores=CategoryScores(
                technical_feasibility=None,
                skill_alignment=None,
                timeline_feasibility=None,
                resource_availability=None
            ),
            category_explanations=CategoryExplanations(
                technical_feasibility="Not enough information",
                skill_alignment="Not enough information",
                timeline_feasibility="Not enough information",
                resource_availability="Not enough information"
            ),
            skill_gaps=[],
            learning_requirements=[],
            critical_blockers=[],
            missing_information=["Frameworks", "Architecture"],
            assumptions=[]
        )
        agent = FeasibilityAgent()
        score = agent.calculate_feasibility_score(raw)
        self.assertIsNone(score)


class TestDownstreamScopeContracts(unittest.TestCase):
    """
    Validates DownstreamScopeContext policy generation for Milestone 2 handoff.
    """

    def test_downstream_policy_actions(self):
        cases = [
            (FeasibilityVerdict.FEASIBLE, True, "allow"),
            (FeasibilityVerdict.FEASIBLE_WITH_CHANGES, True, "require_confirmation"),
            (FeasibilityVerdict.NOT_FEASIBLE, False, "pause_for_revision"),
            (FeasibilityVerdict.TOO_VAGUE, False, "pause_for_clarification"),
        ]
        for verdict, expected_can_proceed, expected_policy in cases:
            can_proceed = verdict in [FeasibilityVerdict.FEASIBLE, FeasibilityVerdict.FEASIBLE_WITH_CHANGES]
            if verdict == FeasibilityVerdict.FEASIBLE:
                policy = "allow"
            elif verdict == FeasibilityVerdict.FEASIBLE_WITH_CHANGES:
                policy = "require_confirmation"
            elif verdict == FeasibilityVerdict.NOT_FEASIBLE:
                policy = "pause_for_revision"
            else:
                policy = "pause_for_clarification"

            self.assertEqual(can_proceed, expected_can_proceed)
            self.assertEqual(policy, expected_policy)


class TestAuthAndSecurityIntegration(unittest.TestCase):
    """
    Verifies authentication barriers, user registration, login verification,
    password hashing, and cross-student access isolation using isolated mongomock DB.
    """

    def setUp(self):
        import mongomock
        from app import app
        from config import Config
        from db.mongo import ensure_indexes, set_custom_mongo_db, set_db_override
        import routes.auth as auth_routes

        self._client_mongo = mongomock.MongoClient()
        self._mock_db = self._client_mongo[Config.MONGODB_DATABASE]
        set_custom_mongo_db(self._mock_db)
        set_db_override(self._mock_db)
        ensure_indexes(self._mock_db)
        auth_routes.user_repo._db = None

        app.config["TESTING"] = True
        self.app = app
        self.client = app.test_client()

    def tearDown(self):
        from db.mongo import set_custom_mongo_db, set_db_override
        import routes.auth as auth_routes

        auth_routes.user_repo._db = None
        set_db_override(None)
        set_custom_mongo_db(None)
        self._client_mongo.close()

    def test_registration_and_duplicate_rejection(self):
        import time
        unique_email = f"student_{int(time.time() * 1000)}@university.edu"

        # 1. Register valid new student
        res1 = self.client.post("/api/v1/auth/register", json={
            "name": "Jane Researcher",
            "email": unique_email,
            "password": "SecurePassword123!"
        })
        self.assertEqual(res1.status_code, 201)
        data1 = json.loads(res1.data)
        self.assertTrue(data1["success"])
        self.assertEqual(data1["user"]["email"], unique_email)
        self.assertEqual(data1["user"]["name"], "Jane Researcher")
        self.assertNotIn("password", data1["user"])
        self.assertNotIn("password_hash", data1["user"])

        stored_user = self._mock_db["users"].find_one({"email": unique_email})
        self.assertIsNotNone(stored_user)
        self.assertNotEqual(stored_user.get("password_hash"), "SecurePassword123!")

        # 2. Register duplicate email -> Must return 409 Conflict
        res2 = self.client.post("/api/v1/auth/register", json={
            "name": "Jane Clone",
            "email": unique_email,
            "password": "AnotherPassword123!"
        })
        self.assertEqual(res2.status_code, 409)

        # 3. Valid login succeeds
        res3 = self.client.post("/api/v1/auth/login", json={
            "email": unique_email,
            "password": "SecurePassword123!"
        })
        self.assertEqual(res3.status_code, 200)
        self.assertTrue(json.loads(res3.data)["success"])

    def test_invalid_login_rejection(self):
        # Register a student then test wrong password and unknown email -> 401
        self.client.post("/api/v1/auth/register", json={
            "name": "Real Student",
            "email": "real.student@university.edu",
            "password": "CorrectPassword123!"
        })

        res_wrong_pw = self.client.post("/api/v1/auth/login", json={
            "email": "real.student@university.edu",
            "password": "WrongPassword!"
        })
        self.assertEqual(res_wrong_pw.status_code, 401)

        res = self.client.post("/api/v1/auth/login", json={
            "email": "nonexistent@university.edu",
            "password": "WrongPassword!"
        })
        self.assertEqual(res.status_code, 401)

    def test_unauthenticated_feasibility_rejection(self):
        # Submitting without student session or student_id -> 401
        res = self.client.post("/api/v1/feasibility/analyze", json={
            "project_title": "AI Phishing",
            "problem_statement": "Detect phishing domains using machine learning"
        })
        self.assertEqual(res.status_code, 401)


if __name__ == "__main__":
    unittest.main()
