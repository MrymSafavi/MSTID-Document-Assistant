function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
        const cookies = document.cookie.split(';');
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            if (cookie.substring(0, name.length + 1) === (name + '=')) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

window.handleDownload = async function(event, prefix, code) {
    event.preventDefault();

    try {
        const response = await fetch(`/download-pdf/?prefix=${prefix}&code=${code}`);

        if (response.ok) {
            const blob = await response.blob();
            const downloadUrl = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = downloadUrl;

            const disposition = response.headers.get('Content-Disposition');
            let filename = `${prefix}_${code}.pdf`;
            if (disposition && disposition.indexOf('attachment') !== -1) {
                const filenameRegex = /filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/;
                const matches = filenameRegex.exec(disposition);
                if (matches != null && matches[1]) {
                    filename = matches[1].replace(/['"]/g, '');
                }
            }

            a.download = filename;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            window.URL.revokeObjectURL(downloadUrl);
        } else {
            const errorData = await response.json();
            showErrorModal(errorData.error || "خطایی در دانلود فایل رخ داد.");
        }
    } catch (error) {
        console.error("Download Error:", error);
        showErrorModal("ارتباط با سرور برقرار نشد.");
    }
};

window.showErrorModal = function(message) {
    const modal = document.getElementById('error-modal');
    const msgEl = document.getElementById('error-modal-message');
    if (modal && msgEl) {
        msgEl.innerText = message;
        modal.style.display = 'flex';
    } else {
        alert(message);
    }
};

window.closeErrorModal = function() {
    const modal = document.getElementById('error-modal');
    if (modal) {
        modal.style.display = 'none';
    }
};

window.showAuthModal = function() {
    const modal = document.getElementById('auth-required-modal');
    const mainContent = document.getElementById('main-content');
    if (modal) {
        modal.style.display = 'flex';
        if (mainContent) mainContent.classList.add('blurred');
    }
};

window.closeAuthModal = function() {
    const modal = document.getElementById('auth-required-modal');
    const mainContent = document.getElementById('main-content');
    if (modal) {
        modal.style.display = 'none';
        if (mainContent) mainContent.classList.remove('blurred');
    }
};

document.addEventListener('DOMContentLoaded', function() {
    const form = document.getElementById('qa-form');
    const queryInput = document.getElementById('query-input');
    const loader = document.getElementById('loader');
    const resultsContainer = document.getElementById('results-container');
    const answerOutput = document.getElementById('answer-output');
    const docsOutput = document.getElementById('docs-output');
    const clearBtn = document.getElementById('clear-btn');
    const needAnswerCheckbox = document.getElementById('need-answer-checkbox');
    const modal = document.getElementById('doc-modal');
    const modalText = document.getElementById('modal-text');
    const closeModal = document.getElementById('close-modal');
    const mainContent = document.getElementById('main-content');
    const submitBtn = form.querySelector('button[type="submit"]');

    const inlineLoginForm = document.getElementById('inline-login-form');
    const inlineLoginError = document.getElementById('inline-login-error');
    const inlineLoginSubmit = document.getElementById('inline-login-submit');
    const authStatusBanner = document.getElementById('auth-status-banner');

    if (inlineLoginForm) {
        inlineLoginForm.addEventListener('submit', async function(e) {
            e.preventDefault();
            inlineLoginError.style.display = 'none';
            inlineLoginSubmit.disabled = true;
            const originalBtnText = inlineLoginSubmit.innerText;
            inlineLoginSubmit.innerText = 'در حال بررسی...';

            const username = document.getElementById('inline-username').value.trim();
            const password = document.getElementById('inline-password').value;

            try {
                const response = await fetch('/ajax-login/', {
                    method: 'POST',
                    credentials: 'same-origin',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': getCookie('csrftoken')
                    },
                    body: JSON.stringify({ username, password })
                });

                const result = await response.json();

                if (response.ok && result.success) {
                    window.IS_AUTHENTICATED = true;
                    closeAuthModal();
                    inlineLoginForm.reset();

                    // به‌روزرسانی نوار وضعیت بالای صفحه به پیام خوش‌آمدگویی
                    if (authStatusBanner) {
                        authStatusBanner.innerHTML = `
                            <div class="user-authenticated-banner" role="status">
                                <div class="user-authenticated-info">
                                    <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                                        <path stroke-linecap="round" stroke-linejoin="round" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"></path>
                                    </svg>
                                    <span>
                                        <strong>${result.display_name}</strong> عزیز، خوش آمدید! ورود شما با موفقیت انجام شد و دسترسی کامل به جزئیات تمامی اسناد (از جمله <strong>«پایان‌نامه‌ها»</strong>) و پاسخ‌های هوشمند برای شما فعال است.
                                    </span>
                                </div>
                                <a href="${window.LOGOUT_URL || '/logout/'}" class="logout-link">خروج</a>
                            </div>
                        `;
                    }

                    // اگر کاربر از قبل سوالی پرسیده بود، بدون پاک شدن سوال، نتایج و پاسخ نهایی را با دسترسی کامل بازخوانی کن
                    if (queryInput && queryInput.value.trim() !== '') {
                        form.dispatchEvent(new Event('submit', { cancelable: true, bubbles: true }));
                    }
                } else {
                    inlineLoginError.innerText = result.error || 'نام کاربری یا رمز عبور اشتباه است.';
                    inlineLoginError.style.display = 'block';
                }
            } catch (err) {
                console.error('Login error:', err);
                inlineLoginError.innerText = 'خطا در برقراری ارتباط با سرور.';
                inlineLoginError.style.display = 'block';
            } finally {
                inlineLoginSubmit.disabled = false;
                inlineLoginSubmit.innerText = originalBtnText;
            }
        });
    }

    let loadingInterval;
    let isAnimating = false;
    let abortController = null;
    let isFetching = false;

    queryInput.addEventListener('input', function() {
        clearBtn.style.display = this.value.length > 0 ? 'block' : 'none';
    });

    clearBtn.addEventListener('click', function() {
        queryInput.value = '';
        clearBtn.style.display = 'none';
        queryInput.focus();
    });

    function startAnswerLoader() {
        if (isAnimating) return;
        isAnimating = true;

        answerOutput.innerHTML = '<div id="typing-loader" style="color: rgb(143, 144, 145); font-weight: bold; margin: 10px 0; border-left: 2px solid #007bff; display: inline-block; padding-left: 4px; min-height: 24px;"></div>';
        const typingLoader = document.getElementById('typing-loader');
        const textToType = "در حال تولید پاسخ نهایی...";
        let charIndex = 0;
        let isDeleting = false;

        loadingInterval = setInterval(() => {
            if (!typingLoader) return;
            typingLoader.innerText = textToType.substring(0, charIndex);

            if (!isDeleting && charIndex <= textToType.length) {
                charIndex++;
                if (charIndex > textToType.length) isDeleting = true;
            } else if (isDeleting && charIndex >= 0) {
                charIndex--;
                if (charIndex === 0) isDeleting = false;
            }
        }, 50);
    }

    function stopAnswerLoader() {
        clearInterval(loadingInterval);
        isAnimating = false;
        if (document.getElementById('typing-loader')) {
            answerOutput.innerHTML = '';
        }
    }

    form.addEventListener('submit', async function(event) {
        event.preventDefault();

        if (isFetching && abortController) {
            abortController.abort();
            return;
        }

        const query = queryInput.value.trim();
        if (!query) return;

        const needAnswer = needAnswerCheckbox ? needAnswerCheckbox.checked : true;

        isFetching = true;
        abortController = new AbortController();
        const originalBtnContent = submitBtn.innerHTML;

        submitBtn.innerHTML = `
            <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" fill="currentColor" viewBox="0 0 16 16" style="vertical-align: middle;">
                <rect width="10" height="10" x="3" y="3" rx="2"/>
            </svg>
        `;
        submitBtn.style.backgroundColor = '#6c757d';
        submitBtn.style.borderColor = '#6c757d';
        submitBtn.style.color = '#ffffff';

        resultsContainer.style.display = 'none';
        answerOutput.innerHTML = '';
        docsOutput.innerHTML = '';

        loader.innerHTML = '<div style="color: rgb(143, 144, 145); font-weight: bold; margin: 20px 0; text-align: center;">در حال جستجو و تحلیل....</div>';
        loader.style.display = 'block';

        try {
            // const response = await fetch('/ask/', {
            //     method: 'POST',
            //     headers: { 'Content-Type': 'application/json' },
            //     body: JSON.stringify({
            //         query: query,
            //         need_final_response: needAnswer
            //     }),
            //     signal: abortController.signal
            // });

            const csrftoken = getCookie('csrftoken');

            const response = await fetch('/ask/', {
                method: 'POST',
                credentials: 'same-origin',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrftoken
                },
                body: JSON.stringify({
                    query: query,
                    need_final_response: needAnswer
                }),
                signal: abortController.signal
            });

            if (!response.ok) throw new Error('Network response was not ok');

            const reader = response.body.getReader();
            const decoder = new TextDecoder("utf-8");
            let buffer = "";
            let accumulatedAnswer = "";
            let answerStarted = false;

            while (true) {
                const { done, value } = await reader.read();
                if (done) {
                    loader.style.display = 'none';
                    break;
                }

                buffer += decoder.decode(value, { stream: true });
                let lines = buffer.split('\n');
                buffer = lines.pop();

                for (let line of lines) {
                    if (!line.trim()) continue;

                    try {
                        const data = JSON.parse(line);
                        loader.style.display = 'none';
                        resultsContainer.style.display = 'block';

                        if (data.type === 'doc') {
                            displaySingleDoc(data.data);

                            if (needAnswer && !answerStarted) {
                                startAnswerLoader();
                            }
                        } else if (data.type === 'no_docs') {
                            docsOutput.innerHTML = '<p>هیچ مدرک مرتبطی یافت نشد.</p>';
                            answerOutput.innerHTML = '<p>برای پرسش مطرح شده، اطلاعاتی در دسترس نیست!</p>';
                        } else if (data.type === 'answer') {
                            if (!answerStarted) {
                                stopAnswerLoader();
                                answerStarted = true;
                            }

                            accumulatedAnswer += data.data;
                            const formattedText = accumulatedAnswer
                                .replace(/\n/g, '<br>')
                                .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
                            answerOutput.innerHTML = formattedText;
                        }
                    } catch (e) {
                        console.error('JSON Parse Error on line:', line, e);
                    }
                }
            }

            if (buffer.trim() !== "") {
                try {
                    const data = JSON.parse(buffer);
                    loader.style.display = 'none';
                    resultsContainer.style.display = 'block';

                    if (data.type === 'answer') {
                        accumulatedAnswer += data.data;
                        const formattedText = accumulatedAnswer
                            .replace(/\n/g, '<br>')
                            .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
                        answerOutput.innerHTML = formattedText;
                    } else if (data.type === 'doc') {
                        displaySingleDoc(data.data);
                    }
                } catch (e) {
                    console.error('Final JSON Parse Error:', e);
                }
            }

        } catch (error) {
            loader.style.display = 'none';
            resultsContainer.style.display = 'block';
            clearInterval(loadingInterval);
            if (error.name === 'AbortError') {
                answerOutput.innerHTML = '<p style="color: #fd7e14; font-weight:bold;">عملیات توسط شما متوقف شد.</p>';
            } else {
                console.error('Error:', error);
                answerOutput.innerHTML = '<p style="color: red;">خطایی در ارتباط با سرور رخ داد.</p>';
            }
        } finally {
            isFetching = false;
            submitBtn.innerHTML = originalBtnContent;
            submitBtn.style.backgroundColor = '';
            submitBtn.style.borderColor = '';
            stopAnswerLoader();
        }
    });

    function displaySingleDoc(doc) {
        const docCard = document.createElement('div');
        docCard.className = 'doc-card';
        const docType = doc.type || doc.doc_type || 'thesis';
        const isThesisRestricted = docType === 'thesis' && (!window.IS_AUTHENTICATED || doc.is_restricted);

        let badgeText = '';
        let badgeClass = '';
        const score = doc.score || 0;
        let lightColor = '#6c757d';

        if (score >= 0.65) {
            lightColor = '#28a745';
        } else if (score >= 0.5) {
            lightColor = '#fd7e14';
        } else if (score >= 0.4) {
            lightColor = '#dc3545';
        }

        docCard.style.borderRight = `6px solid ${lightColor}`;
        docCard.style.boxShadow = `8px 0px 10px -5px ${lightColor}`;

        if (docType === 'thesis') {
            badgeText = 'پایان‌نامه';
            badgeClass = 'badge-thesis';
        } else if (docType === 'Research_Priority') {
            badgeText = 'فراخوان اولویت پژوهشی';
            badgeClass = 'badge-research';
        } else if (docType === 'faq') {
            badgeText = 'سوال متداول';
            badgeClass = 'badge-faq';
        }

        let titleHtml = '';
        let contentHtml = '';
        let hasReadMore = true;
        const title = (doc.full_content && doc.full_content['عنوان']) ? doc.full_content['عنوان'] : 'بدون عنوان';

        if (docType === 'thesis') {
            titleHtml = `<h4><strong>عنوان:</strong> ${title}</h4>`;
            const englishTopic = doc.full_content?.['عنوان انگلیسی'] || '';
            const studentFullName = `${doc.full_content?.['نام دانشجو'] || ''} ${doc.full_content?.['نام خانوادگی دانشجو'] || ''}`.trim();
            const university = doc.full_content?.['دانشگاه/ موسسه'] || 'نامشخص';
            const degree = doc.full_content?.['مقطع پایان نامه'] || 'نامشخص';
            const trackingCode = Number(doc.full_content?.['کد رهگیری'] ?? 0);

            let abstract = doc.full_content?.['چکیده'] || doc.semantic_text || '';
            const previewText = abstract.length > 500 ? abstract.substring(0, 500) + "..." : abstract;

            contentHtml = `
                ${englishTopic ? `<p><strong>موضوع (انگلیسی):</strong> ${englishTopic}</p>` : ''}
                <p><strong>دانشجو:</strong> ${studentFullName || 'نامشخص'}</p>
                <p><strong>دانشگاه / موسسه:</strong> ${university}</p>
                <p><strong>مقطع تحصیلی:</strong> ${degree}</p>
                ${trackingCode ? `<p><strong>کد رهگیری:</strong> ${trackingCode}</p>` : ''}
                <hr>
                <p class="content-text">${previewText}</p>
            `;
        } else if (docType === 'Research_Priority') {
            titleHtml = `<h4><strong>عنوان:</strong> ${title}</h4>`;
            const trackingCode = doc.full_content?.['کد رهگیری'] || '';
            const expert = doc.full_content?.['کارشناس'] || 'نامشخص';
            const department = doc.full_content?.['دپارتمان'] || 'نامشخص';

            contentHtml = `
                <p><strong>کد رهگیری:</strong> ${trackingCode}</p>
                <p><strong>دپارتمان:</strong> ${department}</p>
                <p><strong>کارشناس:</strong> ${expert}</p>
            `;
        } else if (docType === 'faq') {
            const question = doc.full_content?.['پرسش'] || 'بدون پرسش';
            const answer = doc.full_content?.['پاسخ'] || 'پاسخی یافت نشد.';

            titleHtml = `<h4><strong>پرسش:</strong> ${question}</h4>`;
            contentHtml = `<p style="line-height: 1.8;"><strong>پاسخ:</strong> ${answer}</p>`;
            hasReadMore = false;
        }

        const lockIconSvg = isThesisRestricted
            ? `<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                   <rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect>
                   <path d="M7 11V7a5 5 0 0 1 10 0v4"></path>
               </svg>`
            : '';

        const readMoreHtml = hasReadMore
            ? `<span class="read-more-link ${isThesisRestricted ? 'read-more-locked' : ''}" 
                     style="${isThesisRestricted ? '' : 'color: blue; cursor: pointer; text-decoration: underline;'}"
                     title="${isThesisRestricted ? 'برای مشاهده جزئیات کامل پایان‌نامه وارد شوید' : 'مشاهده جزئیات کامل'}">
                   ${lockIconSvg}
                   مطالعه بیشتر
               </span>`
            : '';

        docCard.innerHTML = `
            <div class="doc-header">
                <div class="doc-title-group">
                    <span class="doc-badge ${badgeClass}">${badgeText}</span>
                    ${titleHtml}
                </div>
                <span class="chevron"></span>
            </div>
            <div class="doc-content">
                ${contentHtml}
                ${readMoreHtml}
            </div>
        `;

        const header = docCard.querySelector('.doc-header');
        const content = docCard.querySelector('.doc-content');
        const readMore = docCard.querySelector('.read-more-link');

        header.addEventListener('click', () => {
            content.classList.toggle('visible');
            header.querySelector('.chevron').classList.toggle('rotate');
        });

        if (readMore) {
            readMore.addEventListener('click', (e) => {
                e.stopPropagation();

                // مسدودسازی مشاهده جزئیات پایان‌نامه برای کاربران وارد نشده و نمایش پاپ‌آپ ورود
                if (isThesisRestricted) {
                    showAuthModal();
                    return;
                }

                let allDataHtml = `<div style="line-height: 1.8;">`;
                if (doc.full_content && typeof doc.full_content === 'object') {
                    const trackingCode = doc.full_content['کد رهگیری'] || '';

                    for (const [key, value] of Object.entries(doc.full_content)) {
                        if (value !== null && value !== 'nan' && value !== undefined && value !== '') {
                            const cleanKey = key.replace(/[\s\u200c]/g, '');
                            let isDocOrAttachment = false;
                            let displayKey = key;
                            let filePrefix = '';

                            if (cleanKey === 'مستندات_ویرایششده' || cleanKey === 'مستنداتویرایششده') {
                                isDocOrAttachment = true;
                                displayKey = "مستندات";
                                filePrefix = "Docs";
                            } else if (cleanKey === 'پیوستها_ویرایششده' || cleanKey === 'پیوستهاویرایششده') {
                                isDocOrAttachment = true;
                                displayKey = "پیوست ها";
                                filePrefix = "ATTACHMENTS";
                            }

                            if (isDocOrAttachment) {
                                if (trackingCode) {
                                    allDataHtml += `<p style="margin-bottom: 8px;"><strong>${displayKey}:</strong> برای دانلود فایل <a href="#" onclick="handleDownload(event, '${filePrefix}', '${trackingCode}')" style="color: blue; text-decoration: underline; font-weight: bold">این جا</a> کلیک کنید.</p>`;
                                } else {
                                    allDataHtml += `<p style="margin-bottom: 8px;"><strong>${displayKey}:</strong> امکان دانلود وجود ندارد (کد رهگیری یافت نشد).</p>`;
                                }
                            } else {
                                allDataHtml += `<p style="margin-bottom: 8px;"><strong>${key}:</strong> ${value}</p>`;
                            }
                        }
                    }
                } else {
                    allDataHtml += `<p>اطلاعات بیشتری موجود نیست.</p>`;
                }
                allDataHtml += `</div>`;

                modalText.innerHTML = `
                    <h2 style="margin-bottom: 15px; border-bottom: 1px solid #ccc; padding-bottom: 10px;">${title}</h2>
                    ${allDataHtml}
                `;

                modal.style.display = 'flex';
                mainContent.classList.add('blurred');
            });
        }

        docsOutput.appendChild(docCard);
    }

    if (closeModal) {
        closeModal.addEventListener('click', () => {
            modal.style.display = 'none';
            mainContent.classList.remove('blurred');
        });
    }

    window.addEventListener('click', (event) => {
        if (event.target === modal) {
            modal.style.display = 'none';
            mainContent.classList.remove('blurred');
        }
    });

    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') {
            if (modal && modal.style.display === 'flex') {
                modal.style.display = 'none';
                mainContent.classList.remove('blurred');
            }
            closeAuthModal();
            closeErrorModal();
        }
    });
});