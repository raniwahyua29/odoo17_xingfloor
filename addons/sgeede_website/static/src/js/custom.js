(function () {
    $(document).ready(function(){
        var $body = $('body');
        $body.on('click','.sg-btn-whatsapp',function(){
            if($('.sg-whatsapp-box').hasClass('active')){
                $('.sg-whatsapp-box').removeClass('active');
            } else {
                $('.sg-whatsapp-box').addClass('active');
                greeting();

            }
        });

        function greeting(){
            var time = new Date();
            var timeText = time.toLocaleString('en-US', { hour: 'numeric', minute: 'numeric', hour12: true });
            $('.sg-whatsapp-box .time').text(timeText);
            setTimeout(function() { $('input[name="wa_message"]').focus() }, 1000);

            var curHr = time.getHours()

            if (curHr < 10) {
                var greeting = 'Good morning';
            } else if (curHr < 15) {
                var greeting = 'Good afternoon';
            } else if (curHr < 18) {
                var greeting = 'Good evening';
            } else {
                var greeting = 'Good evening';
            }
            $('.sg-whatsapp-box .greeting').text(greeting);
        }
        $body.on('click','.sg-whatsapp-box .btn-close',function(){
            $('.sg-whatsapp-box').removeClass('active');
        });

        $body.on('submit','.whatsapp-form',function(){
            var phone = $(this).data('phone');
            var message = $('.whatsapp-form input[name=wa_message]').val();
            if($(window).width() > 768){
                window.open("https://web.whatsapp.com/send?phone="+phone+"&text="+message+"");
            } else {
                window.open("https://wa.me/"+phone+"?text="+message+"");
            }
            return false;
        });

        // if($(window).width() > 768){
        //     setTimeout(function(){
        //         $('.sg-whatsapp-box').addClass('active');
        //         greeting();
        //     },3000);
        // }
        let ObserveItem = document.querySelectorAll('.s_show');
        const observer = new IntersectionObserver(
            entries => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        entry.target.classList.remove('s_hidden');
                    }
                })
            },
            {
                threshold: 0,
                rootMargin: "-30px",
            }
        )
    
        ObserveItem.forEach(item => {
            observer.observe(item)
        })
    
        var startERP = 1;
        function erpSlider() {
            var element = document.getElementById('s_erp_radio' + startERP);
            if (element){
                element.checked = true;
            }
            startERP++; 
            if (startERP > 5){
                startERP = 1;
            }
            setTimeout(erpSlider, 2500);
        }
        erpSlider()

        var startHome = 1;
        let homeSliderTimeout;
        const slides = document.getElementsByClassName('s_home_banner_item');
        const totalSlides = slides.length;
        function homeSlider() {
            var element = document.getElementById('s_home_radio' + startHome);
            var bannerElements = document.querySelectorAll('.s_home_banner_item');
            if (element){
                element.checked = true;
                let index = startHome -1
                let transform = 'translateX(' + (-index * 100) + '%)';
                bannerElements.forEach(function(banner, i) {
                    banner.style.transform = transform;
                    if (startHome == (i+1)){
                        var detail = banner.querySelector('.s_home_item_detail');
                        if (detail) {
                            detail.classList.remove('s_hidden');
                        }
                    }
                });
            }
            startHome++; 
            if (startHome > totalSlides){
                startHome = 1;
            }
            homeSliderTimeout = setTimeout(homeSlider, 4000);
        }

        homeSlider()

        function showSlide(index, lap) {
            if (index > totalSlides) {
                startHome = 1;
            } else if (index <= 0) {
                startHome = totalSlides - lap;
            } else {
                startHome = index;
            }

            var bannerElements = document.querySelectorAll('.s_home_banner_item');
            var element = document.getElementById('s_home_radio' + startHome);
            if (element){
                element.checked = true;
            }

            let sequence = startHome - 1
            let transform = 'translateX(' + (-sequence * 100) + '%)';
            bannerElements.forEach(function(banner, i) {
                banner.style.transform = transform;
                if (startHome == (i+1)){
                    var detail = banner.querySelector('.s_home_item_detail');
                    if (detail) {
                        detail.classList.remove('s_hidden');
                    }
                }
            });
        }

        let chevLeft = document.getElementById('s_chevron_left');
        if (chevLeft) {
            chevLeft.addEventListener("click", function(){
                clearTimeout(homeSliderTimeout);
                showSlide(startHome - 1, 0);
                homeSliderTimeout = setTimeout(homeSlider, 4000);
            });
        }
        let chevRight = document.getElementById('s_chevron_right');
        if (chevRight) {
            chevRight.addEventListener("click", function(){
                clearTimeout(homeSliderTimeout);
                showSlide(startHome + 1, 1);
                homeSliderTimeout = setTimeout(homeSlider, 4000);
            });
        }


        var unitItems = document.querySelectorAll('.s_erp_unit');
        var s1MainElements = document.querySelectorAll('.s_s1_main');

        unitItems.forEach(function(unit, index) {
            unit.addEventListener('click', function() {
                unitItems.forEach(function(u) {
                    u.classList.remove('active');
                });

                unit.classList.add('active');

                let transformValue = 'translateX(' + (-index * 100) + '%)';
                s1MainElements.forEach(function(s1Main) {
                    s1Main.style.transform = transformValue;
                });
            });
        });

        let rotationIndex = 0;
        const Cards = document.getElementsByClassName('s_ts_home_card_wrapper');
        const testimonialCards = Cards.length
        function rotateCard(seq) {
            if (seq > testimonialCards - 1){
                rotationIndex = 0
            }else if (seq < 0){
                rotationIndex = testimonialCards -1
            }else{
                rotationIndex = seq
            }
            document.querySelectorAll('.s_ts_home_card_wrapper').forEach((cardWrapper, i) => {
                let initialIndex = parseInt(cardWrapper.dataset.index, 10)
                const rotationOrder = (i + rotationIndex) % testimonialCards + 1;
                let testimonialText = cardWrapper.getElementsByClassName('testimonial_text')[0];
                let index;
                if (rotationOrder >= 4){
                    index = 2 - initialIndex
                }else{
                    index = rotationOrder - initialIndex
                }
                if (rotationOrder == 2){
                    cardWrapper.classList.add('active')
                    testimonialText.innerText = testimonialText.dataset.testimonial;
                }else{
                    let truncateText = getTruncateText(testimonialText.dataset.testimonial, 250);
                    testimonialText.innerText = truncateText;
                    cardWrapper.classList.remove('active')
                }
                
                let transformValue;
                cardWrapper.style.opacity = '1';
                transformValue = 'translateX(' + (index * 100) + '%)';
               
                if(rotationOrder >= 4){
                    cardWrapper.style.zIndex = 10;
                }else{
                    cardWrapper.style.zIndex = rotationOrder == 2? index + 40 : index + 20;
                }
                cardWrapper.style.transform = transformValue;
            });
        }
        rotateCard(rotationIndex+1);
        $(".s_ts_home_card_wrapper").on("click", function(){
            if (window.innerWidth > 793) {
                rotateCard(rotationIndex+1);
            }
            $('.s_ts_home_item').toggleClass('active')
        })
        let chevCardLeft = document.getElementById('s_ts_chev_left');
        let chevCardRight = document.getElementById('s_ts_chev_right');
        if (chevCardLeft) {
            chevCardLeft.addEventListener("click", function(){
                rotateCard(rotationIndex-1);
                $('.s_ts_home_item').toggleClass('active')
            });
        }
        if (chevCardRight) {
            chevCardRight.addEventListener("click", function(){
                rotateCard(rotationIndex+1);
                $('.s_ts_home_item').toggleClass('active')
            });
        }

        function getTruncateText(text, maxLength) {
            if (text.length > maxLength) {
                return text.substring(0, maxLength) + '...';
            } else {
                return text;
            }
        }

        $(".hamburger-icon").on("click", function(){
            $('.s_nav_item').toggleClass('hidden')
            $('.s_dropdown_mobile_country').addClass('hidden')
        })

        $(".s_dropdown_country_container").on("click", function(){
            if(window.innerWidth < 1200){
                $('.s_dropdown_mobile_country').toggleClass('hidden')
                $('.s_nav_item').addClass('hidden')
            }
        })


        var OdooItem = document.querySelectorAll('.s_odoo_item');

        $(".s_odoo_item_header").on("click", function(){
            $(this).toggleClass('active');
        })

        let mainCards = document.getElementsByClassName('s_ts_card_wrapper'); 
        let startCard = 0;
        let testimonialSliderTimeout;
        function testimonialSlider() {
            let key = 2;
            if (window.innerWidth <= 619) {
                key = 0
            }else if (window.innerWidth > 619 && window.innerWidth <= 991){
                key = 1
            }
            
            var testimonialElements = document.querySelectorAll('.s_ts_card_wrapper');
            let transform = 'translateX(' + (-startCard * 100) + '%)';
            testimonialElements.forEach(function(testimonial, i) {
                if (i < startCard || i > startCard + key){
                    testimonial.style.opacity = '0';
                }else{
                    testimonial.style.opacity = '1';
                }
                testimonial.style.transform = transform;
            });
            startCard++
            if (startCard >= mainCards.length - key){
                startCard = 0;
            }
            testimonialSliderTimeout = setTimeout(testimonialSlider, 6000);
        }
        testimonialSlider()

        let chevMainLeft = document.getElementById('s_ts_main_left');
        let chevMainRight = document.getElementById('s_ts_main_right');
        if (chevMainLeft) {
            chevMainLeft.addEventListener("click", function(){
                clearTimeout(testimonialSliderTimeout);
                showTestimonialSlide(startCard - 1);
                testimonialSliderTimeout = setTimeout(testimonialSlider, 6000);
            });
        }
        if (chevMainRight) {
            chevMainRight.addEventListener("click", function(){
                clearTimeout(testimonialSliderTimeout);
                showTestimonialSlide(startCard + 1);
                testimonialSliderTimeout = setTimeout(testimonialSlider, 6000);
            });
        }

        function showTestimonialSlide(seq) {
            let key = 2;
            if (window.innerWidth <= 619) {
                key = 0
            }else if (window.innerWidth > 619 && window.innerWidth <= 991){
                key = 1
            }
            if (seq >= mainCards.length - key){
                startCard = 0;
            }else if(seq < 0){
                startCard = mainCards.length - key - 1
            }else{
                startCard = seq
            }
            
            var testimonialElements = document.querySelectorAll('.s_ts_card_wrapper');
            let transform = 'translateX(' + (-startCard * 100) + '%)';
            testimonialElements.forEach(function(testimonial, i) {
                if (i < startCard || i > startCard + key){
                    testimonial.style.opacity = '0';
                }else{
                    testimonial.style.opacity = '1';
                }
                testimonial.style.transform = transform;
            });
        }

    })
})();
