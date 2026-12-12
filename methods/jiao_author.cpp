#include <chrono>
#include "upstream.hpp"

int main(int argc, char** argv)
{
    if (argc != 6)
        return 2;
    cv::setNumThreads(1);
    cv::Mat left = cv::imread(argv[1], cv::IMREAD_COLOR);
    cv::Mat right = cv::imread(argv[2], cv::IMREAD_COLOR);
    const int disparities = std::stoi(argv[4]);
    const int sigma = std::stoi(argv[5]);
    if (left.empty() || right.empty() || left.size() != right.size() ||
        disparities < 1 || disparities > 255 || disparities >= left.cols)
        return 2;

    const auto start = std::chrono::steady_clock::now();
    cv::cvtColor(left, left, cv::COLOR_BGR2GRAY);
    cv::cvtColor(right, right, cv::COLOR_BGR2GRAY);
    cv::Mat left_disp = AggrBox(AD(left, right, disparities), 7);
    cv::Mat right_disp = AggrBox(AD_r2l(left, right, disparities), 7);
    left.convertTo(left, CV_32F);
    right.convertTo(right, CV_32F);
    cv::Mat restored_left = NLM_multiv_PCA_2v_needle(left, right, left_disp, 7, 19, sigma, 18, 3, "left");
    cv::Mat restored_right = NLM_multiv_PCA_2v_needle(left, right, right_disp, 7, 19, sigma, 18, 3, "right");
    restored_left.convertTo(restored_left, CV_8U);
    restored_right.convertTo(restored_right, CV_8U);
    cv::Mat disparity = AggrBox(AD(restored_left, restored_right, disparities), 7);
    const auto elapsed = std::chrono::steady_clock::now() - start;
    if (!cv::imwrite(argv[3], disparity))
        return 1;
    std::cout << "matching_seconds=" << std::chrono::duration<double>(elapsed).count() << '\n';
    return 0;
}
