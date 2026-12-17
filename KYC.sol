// SPDX-License-Identifier: MIT
pragma solidity >= 0.4.0 <= 0.9.0;

contract KYC {
    string public candidateData;
    string public certificateHash;
    string public verificationStatus;

    function addCandidateData(string memory data) public {
        candidateData = data;
    }

    function getCandidateData() public view returns (string memory) {
        return candidateData;
    }

    function setCertificateHash(string memory hashData) public {
        certificateHash = hashData;
    }

    function getCertificateHash() public view returns (string memory) {
        return certificateHash;
    }

    function setVerificationStatus(string memory vStatus) public {
        verificationStatus = vStatus;
    }

    function getVerificationStatus() public view returns (string memory) {
        return verificationStatus;
    }

    constructor() public {
        candidateData = "";
        certificateHash = "";
        verificationStatus = "";
    }
}
