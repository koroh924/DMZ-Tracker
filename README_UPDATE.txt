V22 업데이트 설정
공개 GitHub 저장소를 만들고 이 ZIP의 모든 파일(.github 포함)을 업로드하세요.
GitHub Actions를 활성화하고 v22 태그를 만들어 푸시하면 Windows 빌드와 공개 Release 생성을 시도합니다.
완성된 Release 설치 EXE를 설치하세요. 로컬 빌드라면 update_repo.txt의 OWNER/REPO를 실제 저장소로 변경한 뒤 빌드하세요.
향후 버전은 updater.VERSION, 앱 제목, installer.iss, 빌드 스크립트, workflow의 버전과 태그를 함께 변경해야 합니다.
업데이트는 사용자 확인 후 설치 마법사를 실행합니다. 공개 저장소 릴리스의 SHA256 검증을 사용하며 코드 서명은 포함하지 않습니다.
Windows 빌드 및 실제 네트워크 업데이트는 미검증입니다.
