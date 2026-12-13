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
    let modal = document.getElementById('error-modal');
    if(modal) {
        document.getElementById('error-modal-message').innerText = message;
        modal.style.display = 'flex';
    } else {
        alert(message); 
    }
}

window.closeErrorModal = function() {
    let modal = document.getElementById('error-modal');
    if(modal) {
        modal.style.display = 'none';
    }
}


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

            const csrftoken = getCookie('csrftoken') || document.querySelector('[name=csrfmiddlewaretoken]')?.value;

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
                        if (data.type === 'access_warning') {
                            let warningBanner = document.getElementById('access-warning-banner');
                            if (!warningBanner) {
                                warningBanner = document.createElement('div');
                                warningBanner.id = 'access-warning-banner';
                                warningBanner.style.cssText = `
                                    background-color: #fff3cd;
                                    color: #856404;
                                    border: 1px solid #ffeeba;
                                    border-right: 5px solid #ffc107;
                                    padding: 12px 16px;
                                    border-radius: 8px;
                                    margin-bottom: 15px;
                                    display: flex;
                                    justify-content: space-between;
                                    align-items: center;
                                    font-size: 14px;
                                    line-height: 1.8;
                                `;
                                resultsContainer.prepend(warningBanner);
                            }
                            warningBanner.innerHTML = `
                                <span>${data.message}</span>
                                <a href="/panel-login/?next=/" style="background: #ffc107; color: #212529; padding: 6px 14px; border-radius: 6px; text-decoration: none; font-weight: bold; white-space: nowrap; margin-right: 12px;">
                                    ورود به حساب
                                </a>
                            `;
                            warningBanner.style.display = 'flex';
                        }

                        if (data.type === 'doc') { 
                            displaySingleDoc(data.data);

                            if (needAnswer && !answerStarted) {
                                startAnswerLoader(); 
                            }
                        }
                        
                        else if (data.type === 'no_docs') {
                            docsOutput.innerHTML = '<p>هیچ مدرک مرتبطی یافت نشد.</p>';
                            answerOutput.innerHTML = '<p>برای پرسش مطرح شده، اطلاعاتی در دسترس نیست!</p>';
                        }
                        
                        else if (data.type === 'answer') {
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
            console.error('Error:', error);
            loader.style.display = 'none';
            resultsContainer.style.display = 'block';
            clearInterval(loadingInterval);
            if (error.name === 'AbortError') {
                console.log('پردازش توسط کاربر متوقف شد.');
                answerOutput.innerHTML = '<p style="color: #fd7e14; font-weight:bold;">عملیات توسط شما متوقف شد.</p>';
            } else {
                console.error('Error:', error);
                answerOutput.innerHTML = '<p style="color: red;">خطایی در ارتباط با سرور رخ داد.</p>';
            }
        }finally {
            isFetching = false;
            submitBtn.innerHTML = originalBtnContent;
            submitBtn.style.backgroundColor = ''; 
            submitBtn.style.borderColor = '';
            stopAnswerLoader();
        }
    });

    async function handleDownload(event, prefix, code) {
        event.preventDefault(); // جلوگیری از پرش صفحه
        const url = `/download-pdf/?prefix=${prefix}&code=${code}`;
        
        try {
            const response = await fetch(url);
            if (!response.ok) {
                const data = await response.json();
                showErrorModal(data.error || 'خطای نامشخصی رخ داد.');
                return;
            }
            
            const blob = await response.blob();
            const downloadUrl = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = downloadUrl;
            
            const contentDisposition = response.headers.get('Content-Disposition');
            let filename = `${prefix}_${code}.pdf`;
            if (contentDisposition && contentDisposition.includes('filename=')) {
                filename = contentDisposition.split('filename=')[1].replace(/"/g, '');
            }
            a.download = filename;
            
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(downloadUrl);
            
        } catch (error) {
            showErrorModal('خطا در ارتباط با سرور.');
        }
    }

    function showErrorModal(message) {
        document.getElementById('error-modal-text').innerText = message;
        document.getElementById('error-modal').style.display = 'flex';
    }

    function closeErrorModal() {
        document.getElementById('error-modal').style.display = 'none';
    }

    document.getElementById('error-modal').addEventListener('click', function(event) {
        if (event.target === this) {
            closeErrorModal();
        }
    });

    
    function displaySingleDoc(doc) {
        const docCard = document.createElement('div');
        docCard.className = 'doc-card';
        const docType = doc.type || doc.doc_type || 'thesis';

        
        let badgeText = '';
        let badgeClass = '';

        const score = doc.score || 0;
        // let lightColor = '';
        let lightColor = '#6c757d';
        let boxShadow = '';

        if (score >= 0.65) {
            lightColor = '#28a745'; // سبز
        } else if (score >= 0.5) {
            lightColor = '#fd7e14'; // نارنجی
        } else if (score >= 0.4) {
            lightColor = '#dc3545'; // قرمز
        }

        docCard.style.borderRight = `6px solid ${lightColor}`;
        docCard.style.boxShadow = `8px 0px 10px -5px ${lightColor}`;

        if (docType === 'thesis') {
            badgeText = 'پایان‌نامه';
            badgeClass = 'badge-thesis';
        } 
        else if (docType === 'Research_Priority') {
            badgeText = 'فراخوان اولویت پژوهشی';
            badgeClass = 'badge-research';
        } 
        else if (docType === 'faq') {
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
            const question = doc.full_content['پرسش'] || 'بدون پرسش';
            const answer = doc.full_content['پاسخ'] || 'پاسخی یافت نشد.';
            
            titleHtml = `<h4><strong>پرسش:</strong> ${question}</h4>`;
            contentHtml = `<p style="line-height: 1.8;"><strong>پاسخ:</strong> ${answer}</p>`;
            hasReadMore = false;
        }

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
                ${hasReadMore ? `<span class="read-more-link" style="color: blue; cursor: pointer; text-decoration: underline;">مطالعه بیشتر</span>` : ''}
            </div>
        `;

        const header = docCard.querySelector('.doc-header');
        const content = docCard.querySelector('.doc-content');
        const readMore = docCard.querySelector('.read-more-link');

        header.addEventListener('click', () => {
            content.classList.toggle('visible');
            header.querySelector('.chevron').classList.toggle('rotate');
        });
        //         if (readMore) {
        //     readMore.addEventListener('click', (e) => {
        //         e.stopPropagation();
                
        //         let allDataHtml = `<div style="line-height: 1.8;">`;
        //         if (doc.full_content) {
        //             const trackingCode = doc.full_content['کد رهگیری'] || '';

        //             for (const [key, value] of Object.entries(doc.full_content)) {
        //                 if (value !== null && value !== 'nan' && value !== undefined && value !== '') {
                            
        //                     // Remove spaces and half-spaces to match safely
        //                     const cleanKey = key.replace(/[\s\u200c]/g, '');
        //                     let isDocOrAttachment = false;
        //                     let displayKey = key;
        //                     let filePrefix = '';

        //                     // Apply logic based on the key
        //                     if (cleanKey === 'مستندات_ویرایششده' || cleanKey === 'مستنداتویرایششده') {
        //                         isDocOrAttachment = true;
        //                         displayKey = "مستندات";
        //                         filePrefix = "Docs";
        //                     } else if (cleanKey === 'پیوستها_ویرایششده' || cleanKey === 'پیوستهاویرایششده') {
        //                         isDocOrAttachment = true;
        //                         displayKey = "پیوست ها";
        //                         filePrefix = "ATTACHMENTS";
        //                     }
                            
        //                     if (isDocOrAttachment) {
        //                         if (trackingCode) {
        //                             allDataHtml += `<p style="margin-bottom: 8px;"><strong>${displayKey}:</strong> برای دانلود فایل <a href="#" onclick="handleDownload(event, '${filePrefix}', '${trackingCode}')" style="color: blue; text-decoration: underline; font-weight: bold">این جا</a> کلیک کنید.</p>`;
        //                         } else {
        //                             allDataHtml += `<p style="margin-bottom: 8px;"><strong>${displayKey}:</strong> امکان دانلود وجود ندارد (کد رهگیری یافت نشد).</p>`;
        //                         }
        //                     }
        //                     else {
        //                         allDataHtml += `<p style="margin-bottom: 8px;"><strong>${key}:</strong> ${value}</p>`;
        //                     }
        //                 }
        //             }
        //         } else {
        //             allDataHtml += `<p>اطلاعات بیشتری موجود نیست.</p>`;
        //         }
        //         allDataHtml += `</div>`;

        //         modalText.innerHTML = `
        //             <h2 style="margin-bottom: 15px; border-bottom: 1px solid #ccc; padding-bottom: 10px;">${title}</h2>
        //             ${allDataHtml}
        //         `;
                
        //         modal.style.display = 'flex';
        //         mainContent.classList.add('blurred');
        //     });
        // }

        if (readMore) {
            readMore.addEventListener('click', (e) => {
                e.stopPropagation();

                // Check if the backend marked this document as locked for unauthenticated users
                if (doc.is_locked) {
                    modalText.innerHTML = `
                        <div style="text-align: center; padding: 25px 15px; line-height: 2;">
                            <div style="font-size: 42px; margin-bottom: 10px;">🔒</div>
                            <h3 style="color: #dc3545; margin-bottom: 12px;">دسترسی محدود شده است</h3>
                            <p style="color: #555; margin-bottom: 20px;">
                                برای مشاهده جزئیات کامل <strong>«${title}»</strong> و دانلود مستندات و پیوست‌ها، باید با حساب کاربری مجاز وارد سامانه شوید.
                            </p>
                            <a href="/panel-login/?next=/" style="display: inline-block; background-color: #007bff; color: #fff; padding: 10px 24px; border-radius: 6px; text-decoration: none; font-weight: bold;">
                                ورود به حساب کاربری
                            </a>
                        </div>
                    `;
                    modal.style.display = 'flex';
                    mainContent.classList.add('blurred');
                    return;
                }

                // Existing logic for authenticated users with full access
                let allDataHtml = `<div style="line-height: 1.8;">`;
                if (doc.full_content) {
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
        if (event.target == modal) {
            modal.style.display = 'none';
            mainContent.classList.remove('blurred');
        }
    });
});

