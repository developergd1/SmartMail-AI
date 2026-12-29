(function () {
    "use strict";

    var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var animatedElements = document.querySelectorAll(
        ".gi-reveal, .gi-brand-wall, .gi-orbit:not([data-service-orbit]), .gi-industry-orbit"
    );

    if ("IntersectionObserver" in window && !reduceMotion) {
        var observer = new IntersectionObserver(function (entries, currentObserver) {
            entries.forEach(function (entry) {
                if (entry.isIntersecting) {
                    entry.target.classList.add("is-visible");
                    currentObserver.unobserve(entry.target);
                }
            });
        }, { threshold: 0.16 });

        animatedElements.forEach(function (element) {
            observer.observe(element);
        });
    } else {
        animatedElements.forEach(function (element) {
            element.classList.add("is-visible");
        });
    }

    document.querySelectorAll("[data-process-switcher]").forEach(function (switcher) {
        var tabs = switcher.querySelectorAll("[data-process-tab]");
        var panels = switcher.querySelectorAll("[data-process-panel]");

        tabs.forEach(function (tab) {
            tab.addEventListener("click", function () {
                var selected = tab.getAttribute("data-process-tab");
                tabs.forEach(function (otherTab) {
                    var active = otherTab === tab;
                    otherTab.setAttribute("aria-selected", String(active));
                    otherTab.tabIndex = active ? 0 : -1;
                });
                panels.forEach(function (panel) {
                    var active = panel.getAttribute("data-process-panel") === selected;
                    panel.hidden = !active;
                    panel.setAttribute("aria-hidden", String(!active));
                });
            });
        });
    });

    var faqData = [
        {
            q: "What is Growth India and how do you differ from traditional recruitment agencies?",
            a: "Growth India (a division of <strong>PPM Business Management Pvt. Ltd.</strong>) operates as your <strong>Strategic Manpower Partner</strong>. Unlike volume-driven agencies, we prioritize <strong>quality over volume</strong> with rigorous 3-tier candidate screening, ensuring high retention and long-term organizational success."
        },
        {
            q: "What comprehensive staffing and HR solutions does Growth India provide?",
            a: "We offer end-to-end workforce solutions including <strong>Permanent Recruitment</strong>, <strong>Contractual Staffing</strong>, <strong>CXO &amp; Executive Search</strong>, <strong>RPO (Recruitment Process Outsourcing)</strong>, and complete <strong>Payroll &amp; Statutory Compliance Management</strong>."
        },
        {
            q: "Which industry sectors does Growth India specialize in recruiting for?",
            a: "We power talent pipelines across 7 key sectors: <strong>IT (Software &amp; Hardware)</strong>, <strong>Logistics &amp; Supply Chain</strong>, <strong>Healthcare &amp; Hospitals</strong>, <strong>FMCG &amp; Retail</strong>, <strong>Hospitality</strong>, <strong>Life Sciences</strong>, and <strong>Corporate Legal</strong>."
        },
        {
            q: "What is Growth India's track record, pan-India reach, and placement scale?",
            a: "With a footprint across <strong>48+ Indian cities</strong>, we have achieved <strong>4,000+ successful placements</strong> for leading brands like Swiggy, Delhivery, Bigbasket, and Bajaj Electronics—backed by a rapid <strong>24–72 hour</strong> candidate mobilization SLA."
        },
        {
            q: "Who leads Growth India and what corporate background drives your vision?",
            a: "Growth India is spearheaded by Founder &amp; CEO <strong>Pravin Kumar Mishra</strong>, supported by expert recruitment strategists and HR consultants with deep expertise in executive search, workforce compliance, and pan-India talent operations."
        },
        {
            q: "How does Growth India guarantee candidate quality and background credibility?",
            a: "Every candidate undergoes a strict <strong>3-tier evaluation</strong>: comprehensive technical &amp; domain assessment, rigorous reference &amp; credential verification, and behavioral-cultural alignment checks—delivering only the <strong>top 5% of qualified talent</strong>."
        },
        {
            q: "Why should enterprises partner with Growth India instead of relying only on internal HR?",
            a: "Partnering with us cuts hiring cycle times by up to <strong>60%</strong>. We manage end-to-end sourcing, preliminary vetting, and compliance, freeing internal HR teams to focus purely on culture, retention, and strategic business growth."
        }
    ];

    document.querySelectorAll("[data-home-faq]").forEach(function (root) {
        var bubble = root.querySelector("[data-faq-bubble]");
        var speaker = root.querySelector("[data-faq-speaker]");
        var counter = root.querySelector("[data-faq-counter]");
        var message = root.querySelector("[data-faq-message]");
        var next = root.querySelector("[data-faq-next]");
        var previous = root.querySelector("[data-faq-prev]");
        var accordion = root.querySelector("[data-faq-accordion]");
        var index = 0;
        var answering = false;
        var changing = false;

        function render() {
            changing = true;
            bubble.classList.add("is-changing");
            window.setTimeout(function () {
                bubble.dataset.mode = answering ? "answer" : "question";
                speaker.innerHTML = answering
                    ? '<i class="fa-solid fa-circle-check" aria-hidden="true"></i> Growth India Expert'
                    : '<i class="fa-solid fa-circle-question" aria-hidden="true"></i> Client Question';
                counter.textContent = (answering ? "Answer " : "Question ") + (index + 1) + " of " + faqData.length;
                message.innerHTML = answering ? faqData[index].a : faqData[index].q;
                previous.disabled = !answering && index === 0;
                next.innerHTML = answering && index === faqData.length - 1
                    ? 'Restart Dialogue <i class="fa-solid fa-rotate-right" aria-hidden="true"></i>'
                    : answering
                        ? 'Next Question <i class="fa-solid fa-arrow-right" aria-hidden="true"></i>'
                        : 'Next: See Answer <i class="fa-solid fa-arrow-right" aria-hidden="true"></i>';
                bubble.classList.remove("is-changing");
                changing = false;
            }, 170);
        }

        function renderAccordion() {
            faqData.forEach(function (item, itemIndex) {
                var details = document.createElement("details");
                details.className = "gi-faq__item";

                var summary = document.createElement("summary");
                summary.className = "gi-faq__summary";
                summary.textContent = (itemIndex + 1) + ". " + item.q;

                var answer = document.createElement("div");
                answer.className = "gi-faq__answer";
                answer.innerHTML = item.a;

                details.appendChild(summary);
                details.appendChild(answer);
                details.addEventListener("toggle", function () {
                    if (details.open) {
                        accordion.querySelectorAll("details[open]").forEach(function (other) {
                            if (other !== details) other.open = false;
                        });
                    }
                });
                accordion.appendChild(details);
            });
        }

        next.addEventListener("click", function () {
            if (changing) return;
            if (!answering) {
                answering = true;
            } else if (index === faqData.length - 1) {
                index = 0;
                answering = false;
            } else {
                index += 1;
                answering = false;
            }
            render();
        });

        previous.addEventListener("click", function () {
            if (changing || previous.disabled) return;
            if (answering) {
                answering = false;
            } else {
                index -= 1;
                answering = true;
            }
            render();
        });

        renderAccordion();
        render();
    });

    document.querySelectorAll(".gi-process__tab").forEach(function (tab) {
        tab.addEventListener("keydown", function (event) {
            if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
            var tabs = Array.from(tab.closest("[data-process-switcher]").querySelectorAll(".gi-process__tab"));
            var current = tabs.indexOf(tab);
            var delta = event.key === "ArrowRight" ? 1 : -1;
            var target = tabs[(current + delta + tabs.length) % tabs.length];
            target.focus();
            target.click();
        });
    });

    document.querySelectorAll(".gi-hero__media video").forEach(function (video) {
        if (reduceMotion) {
            video.pause();
            return;
        }
        video.muted = true;
        var playPromise = video.play();
        if (playPromise && typeof playPromise.catch === "function") {
            playPromise.catch(function () {
                video.setAttribute("data-autoplay-blocked", "true");
            });
        }
    });
})();
